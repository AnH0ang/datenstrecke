import time
import uuid
from datetime import datetime, timedelta

import structlog
from django.conf import settings
from django.db import close_old_connections
from django.utils import timezone

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations.cleaning import environments_delete
from datenstrecke.integrations.environments import environment_ensure, environment_name
from datenstrecke.projects import repositories
from datenstrecke.projects.models import Project
from datenstrecke.projects.templates import TEMPLATES

logger = structlog.get_logger(__name__)

LOCK = "uv.lock"
UNUSED = timedelta(days=7)
"""An environment that no branch has any more is kept this long, for whoever goes back to an older commit."""


def environments_warm() -> None:
    """Install the environments of the templates, so that a new project starts at once."""
    for name, files in template_files().items():
        folder = settings.ENVIRONMENTS_DIR / "templates" / uuid.uuid4().hex[:8]
        folder.mkdir(parents=True, exist_ok=True)
        for file in ("pyproject.toml", LOCK):
            (folder / file).write_text(files[file])
        try:
            environment_ensure(folder)
            logger.info("template environment is ready", template=name)
        except ApplicationError as error:
            logger.warning("template environment was not installed", template=name, error=str(error))


def template_files() -> dict[str, dict[str, str]]:
    # An empty project has the environment of the example that it shares its lockfile with.
    names = {template.example: template for template in TEMPLATES.values()}
    return {name: template.files(name, source=str(settings.PACKAGE_DIR)) for name, template in names.items()}


def environments_watch() -> None:
    """Once a day, in every worker. A schedule would reach only one of them, and each can have a disk of its own."""
    while True:
        try:
            environments_collect()
        except Exception:
            logger.exception("old environments were not deleted")
        finally:
            close_old_connections()
        time.sleep(timedelta(days=1).total_seconds())


def environments_collect(*, now: datetime | None = None) -> list[str]:
    """Delete the environments on this worker that no branch, no template and no process needs.

    If the files of a project can't be read, nothing is deleted.
    """
    locks = [files[LOCK] for files in template_files().values()]
    for project in Project.objects.all():
        locks += [
            lock_read(folder=project.folder, branch=branch.name) for branch in repositories.branch_list(project.folder)
        ]
    keep = {environment_name(lock.encode()) for lock in locks}
    return environments_delete(keep=keep, unused_since=(now or timezone.now()) - UNUSED)


def lock_read(*, folder: str, branch: str) -> str:
    try:
        return repositories.file_read(folder, branch, LOCK)[0]
    except ApplicationError as error:
        if error.code != "unknown_file":
            raise
        # A branch without one can't run anything.
        return ""
