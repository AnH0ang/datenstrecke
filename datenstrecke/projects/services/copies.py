import shutil
from dataclasses import dataclass

import structlog
from django.db import transaction

from datenstrecke.connections.services import connections_copy
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.documents import DocumentError, document_dump, document_load
from datenstrecke.engine.flow import MANIFEST
from datenstrecke.engine.formatting import document_format
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, Project
from datenstrecke.projects.selectors.projects import definition_get
from datenstrecke.projects.services.projects import project_describe, project_members_create
from datenstrecke.runs.models import TriggerState
from datenstrecke.runs.selectors.triggers import triggers_get
from datenstrecke.users.models import User

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class Copied:
    project: Project
    without_secrets: list[str]
    """The connections that need their secrets again."""
    paused: list[str]
    """The triggers that wait until somebody resumes them."""


@transaction.atomic
def project_copy(*, source: Project, slug: str, description: str, data: bool, actor: User) -> Copied:
    """A new project with the files on `main` of another one, their history, and its connections without secrets.

    Snapshots, models and runs stay behind, because a build makes them again. So do the members, the notification
    channels and the language models, and the address of the git host, which only one project can push to. The
    triggers are paused, or the copy would soon write to the same places as the original, and those that are called have
    no address yet.
    """
    project = Project(slug=slug, keep_snapshots=source.keep_snapshots, keep_days=source.keep_days, created_by=actor)
    project.full_clean()
    project.save()
    try:
        repositories.repository_copy(source.slug, slug)
        manifest_rename(project=project, source=source, description=description, actor=actor)
        if data and source.data_folder.exists():
            shutil.copytree(source.data_folder, project.data_folder, symlinks=True, dirs_exist_ok=True)
        without_secrets = connections_copy(source=source, target=project)
        paused = [*triggers_get(project=project)]
        for name in paused:
            state = TriggerState(project=project, name=name, paused=True)
            state.full_clean()
            state.save()
        project_describe(project=project)
        project_members_create(project=project, actor=actor)
    except Exception as error:
        # The database rolls back by itself, the disk does not.
        repositories.repository_delete(slug)
        shutil.rmtree(project.data_folder, ignore_errors=True)
        if isinstance(error, OSError):
            raise ApplicationError(f"The data of {source.slug} could not be copied: {error}", code="copy") from error
        raise
    logger.info("project copied", project=slug, source=source.slug, data=data)
    return Copied(project=project, without_secrets=without_secrets, paused=paused)


def manifest_rename(*, project: Project, source: Project, description: str, actor: User) -> None:
    """The first commit of the copy. `datenstrecke push` finds the project by the name in its manifest."""
    text, _ = repositories.file_read(project.slug, MAIN, MANIFEST)
    try:
        manifest = document_load(text)
    except DocumentError as error:
        raise ApplicationError(f"{MANIFEST} of {source.slug} can't be read: {error.message}", code="syntax") from error
    manifest["project"] = project.slug
    if description:
        manifest["description"] = description
    files = {MANIFEST: document_format(document_dump(manifest))}
    repositories.commit_write(project.slug, MAIN, files, f"Copy {source.slug}", actor.label, actor.email)
    if definition_get(project=project, ref=MAIN).manifest is None:
        raise ApplicationError(f"{MANIFEST} of {source.slug} has errors. Correct them first", code="invalid_definition")
