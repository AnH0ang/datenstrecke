import shutil
from collections.abc import Mapping
from typing import Any

import structlog
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext_noop as _

from datenstrecke.access.models import Role, RoleBinding
from datenstrecke.access.selectors import instance_admin
from datenstrecke.access.services import binding_set
from datenstrecke.assistant.services.language_models import ollama_connect
from datenstrecke.catalog.selectors.offers import key_awaited
from datenstrecke.catalog.selectors.sharing import reader_list
from datenstrecke.common.services import model_update
from datenstrecke.connections.services import connection_set
from datenstrecke.core.documents import document_dump, document_load
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.core.formatting import document_format
from datenstrecke.flows.flow import MANIFEST
from datenstrecke.flows.loading import project_load
from datenstrecke.integrations.mlflow import models_delete
from datenstrecke.integrations.store import store_open
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, Project
from datenstrecke.projects.services.remotes import remote_check
from datenstrecke.projects.templates import template_get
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
    demo: bool = False,
) -> Project:
    project = Project(
        slug=slug,
        description=description,
        remote_url=remote_url,
        remote_token=remote_token,
        created_by=actor,
        demo=demo,
    )
    project.full_clean()
    key_check(project=project, actor=actor)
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
    ollama_connect(project=project)
    logger.info("project created", project=slug, template=template, cloned=bool(remote_url))
    return project


def key_check(*, project: Project, actor: User) -> None:
    """A key that another project shares with, or reads from, is worth something before anybody has it.

    Only an administrator of the instance can take it. Everybody else hears what they hear about a key that is in use,
    or they could find out who shares with whom.
    """
    if key_awaited(project.slug) and not instance_admin(user=actor):
        raise ValidationError({"slug": project.unique_error_message(Project, ("slug",))})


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
    """Change the settings of a project. The token for the git host goes to no other address than its own."""
    if data.get("remote_url"):
        remote_check(data["remote_url"])
    moved = data.get("remote_url", project.remote_url) != project.remote_url
    if moved and project.remote_token and not data.get("remote_token"):
        if data["remote_url"]:
            raise ApplicationError(
                _("The address has changed, so the token has to be given again"), code="secrets_needed"
            )
        data = {**data, "remote_token": ""}
    fields = ["remote_url", "remote_token", "keep_snapshots", "keep_days"]
    return model_update(instance=project, fields=fields, data=data)[0]


@transaction.atomic
def project_delete(*, project: Project, despite_readers: bool = False) -> None:
    """Delete everything of a project. `despite_readers` says that the projects that read its datasets may break."""
    readers = [*dict.fromkeys(reader.project for reader in reader_list(project=project))]
    if readers and not despite_readers:
        message = _("{readers} read datasets that {slug} shares, and could no longer build them")
        raise ApplicationError(
            message, code="has_readers", values={"readers": ", ".join(readers), "slug": project.slug}
        )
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
