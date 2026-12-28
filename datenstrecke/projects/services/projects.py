import shutil
from collections.abc import Mapping
from typing import Any

import structlog
from django.conf import settings
from django.db import transaction

from datenstrecke.access.models import Role, RoleBinding
from datenstrecke.access.services import binding_set
from datenstrecke.common.services import model_update
from datenstrecke.connections.services import connection_set
from datenstrecke.engine.documents import document_dump, document_load
from datenstrecke.engine.flow import MANIFEST
from datenstrecke.engine.formatting import document_format
from datenstrecke.engine.loading import project_load
from datenstrecke.engine.templates import template_get
from datenstrecke.integrations.mlflow import models_delete
from datenstrecke.integrations.store import store_open
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, Project
from datenstrecke.projects.services.remotes import remote_check
from datenstrecke.runs.services.triggers import triggers_hold
from datenstrecke.users.models import User
from datenstrecke.users.services import service_account_create

logger = structlog.get_logger(__name__)


@transaction.atomic
def project_create(
    *,
    slug: str,
    actor: User,
    description: str = "",
    template: str = "empty",
    remote_url: str = "",
    remote_token: str = "",
) -> Project:
    project = Project(
        slug=slug, description=description, remote_url=remote_url, remote_token=remote_token, created_by=actor
    )
    project.full_clean()
    project.save()
    try:
        repository_fill(project=project, template=template, actor=actor)
        triggers_hold(project=project)
    except Exception:
        # The database rolls back by itself, the disk does not.
        repositories.repository_delete(slug)
        shutil.rmtree(project.data_folder, ignore_errors=True)
        raise
    project_describe(project=project)
    project_members_create(project=project, actor=actor)
    logger.info("project created", project=slug, template=template, cloned=bool(remote_url))
    return project


def project_members_create(*, project: Project, actor: User) -> None:
    """Who a new project starts with: its administrator, and the account that its triggers run as."""
    everywhere, prod = RoleBinding.Environments.ALL, RoleBinding.Environments.PROD
    binding_set(role=Role.objects.get(name="admin"), project=project, environments=everywhere, actor=None, user=actor)
    account = service_account_create(project=project, name="trigger")
    binding_set(role=Role.objects.get(name="trigger"), project=project, environments=prod, actor=None, user=account)


def repository_fill(*, project: Project, template: str, actor: User) -> None:
    """The first commit: a clone of a remote, or the files of a template with its demo data and its connections."""
    slug = project.slug
    if project.remote_url:
        remote_check(project.remote_url)
        repositories.repository_clone(slug, project.remote_url, project.remote_token)
        return
    chosen = template_get(template)
    files = chosen.files(slug, source=str(settings.PACKAGE_DIR))
    if project.description:
        manifest = document_load(files[MANIFEST])
        manifest["description"] = project.description
        files[MANIFEST] = document_format(document_dump(manifest))
    repositories.repository_create(slug)
    repositories.commit_write(slug, MAIN, files, "Create the project", actor.label, actor.email)
    chosen.seed(project.data_folder, project.data_folder / "uploads")
    for name, bindings in chosen.connections(project.data_folder).items():
        connection_set(project=project, name=name, description="Demo data", bindings=bindings)


def project_describe(*, project: Project) -> None:
    manifest = project_load(repositories.files_read(project.slug, MAIN)).manifest
    if manifest:
        data = {"description": manifest.description[:500]}
        model_update(instance=project, fields=["description"], data=data)


@transaction.atomic
def project_update(*, project: Project, data: Mapping[str, Any]) -> Project:
    if data.get("remote_url"):
        remote_check(data["remote_url"])
    fields = ["remote_url", "remote_token", "keep_snapshots", "keep_days"]
    project, _ = model_update(instance=project, fields=fields, data=data)
    return project


@transaction.atomic
def project_delete(*, project: Project) -> None:
    slug, folder, store = project.slug, project.data_folder, store_open(project.slug)

    def files_delete() -> None:
        repositories.repository_delete(slug)
        shutil.rmtree(folder, ignore_errors=True)
        store.delete(store.root)
        logger.info("project deleted", project=slug)
        # The last step, because MLflow can be away. The project is gone either way.
        models_delete(project=slug)

    # Runs and snapshots point at the accounts of the project, so they go first.
    project.runs.all().delete()
    project.delete()
    transaction.on_commit(files_delete)
