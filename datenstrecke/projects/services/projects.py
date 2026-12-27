import shutil
from typing import Any

import structlog
from django.conf import settings
from django.db import transaction

from datenstrecke.access.models import Role
from datenstrecke.access.services import binding_set
from datenstrecke.connections.services import connection_set
from datenstrecke.engine.documents import document_dump, document_load
from datenstrecke.engine.flow import MANIFEST
from datenstrecke.engine.formatting import document_format
from datenstrecke.engine.loading import project_load
from datenstrecke.engine.templates import template_files, template_seed
from datenstrecke.integrations.store import store_open
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, Project
from datenstrecke.projects.services.remotes import remote_check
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
    except Exception:
        # The database rolls back by itself, the disk does not.
        repositories.repository_delete(slug)
        shutil.rmtree(project.data_folder, ignore_errors=True)
        raise
    project_describe(project=project)
    binding_set(role=Role.objects.get(name="admin"), project=project, environments="all", actor=None, user=actor)
    account = service_account_create(project=project, name="trigger")
    binding_set(role=Role.objects.get(name="trigger"), project=project, environments="prod", actor=None, user=account)
    logger.info("project created", project=slug, template=template, cloned=bool(remote_url))
    return project


def repository_fill(*, project: Project, template: str, actor: User) -> None:
    """The first commit: a clone of a remote, or the files of a template with its demo data."""
    slug = project.slug
    if project.remote_url:
        remote_check(project.remote_url)
        repositories.repository_clone(slug, project.remote_url, project.remote_token)
        return
    files = template_files(template, slug, source=str(settings.PACKAGE_DIR))
    if project.description:
        manifest = document_load(files[MANIFEST])
        manifest["description"] = project.description
        files[MANIFEST] = document_format(document_dump(manifest))
    repositories.repository_create(slug)
    repositories.commit_write(slug, MAIN, files, "Create the project", actor.label, actor.email)
    template_seed(template, project.data_folder)
    if template == "churn":
        for name, prod, dev in (("lake", "lake", "lake"), ("warehouse", "warehouse/prod", "warehouse/dev")):
            bindings = {"prod": {"type": "local", "root": prod}, "dev": {"type": "local", "root": dev}}
            connection_set(project=project, name=name, description="Demo data", bindings=bindings)


def project_describe(*, project: Project) -> None:
    manifest = project_load(repositories.files_read(project.slug, MAIN)).manifest
    if manifest:
        project.description = manifest.description[:500]
        project.save(update_fields=["description", "updated_at"])


@transaction.atomic
def project_update(*, project: Project, values: dict[str, Any]) -> Project:
    if values.get("remote_url"):
        remote_check(values["remote_url"])
    for name, value in values.items():
        setattr(project, name, value)
    project.full_clean()
    project.save()
    return project


@transaction.atomic
def project_delete(*, project: Project) -> None:
    slug, folder, store = project.slug, project.data_folder, store_open(project.slug)

    def files_delete() -> None:
        repositories.repository_delete(slug)
        shutil.rmtree(folder, ignore_errors=True)
        store.delete(store.root)
        logger.info("project deleted", project=slug)

    # Runs and snapshots point at the accounts of the project, so they go first.
    project.runs.all().delete()
    project.delete()
    transaction.on_commit(files_delete)
