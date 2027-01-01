import shutil
from dataclasses import dataclass

import structlog
from django.db import transaction
from django.utils.translation import gettext_noop as _

from datenstrecke.catalog.selectors.offers import offers_find, sharing_get
from datenstrecke.connections.selectors import connections_refused
from datenstrecke.connections.services.connections import connections_copy
from datenstrecke.core.documents import DocumentError, document_dump, document_load
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.core.formatting import document_format
from datenstrecke.flows.flow import MANIFEST
from datenstrecke.organizations.models import Organization
from datenstrecke.organizations.services.limits import limit_projects_check
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, Project
from datenstrecke.projects.selectors.projects import definition_get
from datenstrecke.projects.services.projects import key_check, project_describe, project_members_create, slug_free
from datenstrecke.runs.services.triggers import triggers_hold
from datenstrecke.users.models import User

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class Copied:
    project: Project
    without_secrets: list[str]
    """The connections that need their secrets again."""
    paused: list[str]
    """The triggers that wait until somebody resumes them."""
    not_shared: list[str]
    """The datasets of other projects that the original may read and the copy may not, as `PROJECT/DATASET`."""
    refused: list[str]
    """The connections that lead to a shared one, which the copy may not use yet."""


@transaction.atomic
def project_copy(
    *,
    source: Project,
    slug: str,
    description: str,
    data: bool,
    actor: User,
    organization: Organization | None = None,
) -> Copied:
    """A new project with the files on `main` of another one, their history, and its connections without secrets.

    Snapshots, models and runs stay behind, because a build makes them again. So do the members, the notification
    channels and the language models, and the address of the git host, which only one project can push to. The
    triggers are paused, or the copy would soon write to the same places as the original, and those that are called have
    no address yet.
    """
    owner = organization or source.organization
    limit_projects_check(organization=owner)
    project = Project(
        slug=slug_free(slug=slug, organization=owner),
        organization=owner,
        keep_snapshots=source.keep_snapshots,
        keep_days=source.keep_days,
        created_by=actor,
    )
    project.full_clean()
    key_check(project=project, actor=actor)
    project.save()
    try:
        repositories.repository_copy(source.folder, project.folder)
        manifest_rename(project=project, source=source, description=description, actor=actor)
        if data and source.data_folder.exists():
            shutil.copytree(source.data_folder, project.data_folder, symlinks=True, dirs_exist_ok=True)
        without_secrets = connections_copy(source=source, target=project)
        paused = triggers_hold(project=project)
        project_describe(project=project)
        project_members_create(project=project, actor=actor)
    except Exception as error:
        # The database rolls back by itself, the disk does not.
        repositories.repository_delete(project.folder)
        shutil.rmtree(project.data_folder, ignore_errors=True)
        if isinstance(error, OSError):
            raise ApplicationError(
                _("The data of {slug} could not be copied: {error}"),
                code="copy",
                values={"slug": source.slug, "error": error},
            ) from error
        raise
    logger.info("project copied", project=project.slug, source=source.slug, data=data)
    # Who may read a dataset is named by its project, so nobody gets at one by copying a project that may.
    read = {*sharing_get(source.slug).reads.values()}
    lost = {*offers_find(project=source, paths=read)} - {*offers_find(project=project, paths=read)}
    return Copied(
        project=project,
        without_secrets=without_secrets,
        paused=paused,
        not_shared=sorted(lost),
        refused=connections_refused(project=project),
    )


def manifest_rename(*, project: Project, source: Project, description: str, actor: User) -> None:
    """The first commit of the copy. `datenstrecke push` finds the project by the name in its manifest."""
    text = repositories.file_read(project.folder, MAIN, MANIFEST)[0]
    try:
        manifest = document_load(text)
    except DocumentError as error:
        raise ApplicationError(
            _("{manifest} of {slug} can't be read: {message}"),
            code="syntax",
            values={"manifest": MANIFEST, "slug": source.slug, "message": error.message},
        ) from error
    manifest["project"] = project.slug
    if description:
        manifest["description"] = description
    files = {MANIFEST: document_format(document_dump(manifest))}
    repositories.commit_write(project.folder, MAIN, files, f"Copy {source.slug}", actor.label, actor.email)
    if definition_get(project=project, ref=MAIN).manifest is None:
        raise ApplicationError(
            _("{manifest} of {slug} has errors. Correct them first"),
            code="invalid_definition",
            values={"manifest": MANIFEST, "slug": source.slug},
        )
