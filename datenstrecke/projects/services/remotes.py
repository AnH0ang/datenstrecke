"""The git host that a project is connected to. `runs/services/remote_sync.py` brings both sides together."""

from urllib.parse import urlsplit

import structlog
from django.db import transaction
from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import temporal
from datenstrecke.integrations.outgoing import address_check
from datenstrecke.projects import repositories
from datenstrecke.projects.models import Project

logger = structlog.get_logger(__name__)


def remote_check(url: str) -> None:
    """Only addresses on the network. A path or file:// would read the server's own disk."""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise ApplicationError(_("Give an https address without a user name or password"), code="remote_url")
    address_check(url)


def remote_sync_start(*, project: Project, sent_only: bool = False) -> None:
    """Bring both sides together in the background, soon after something has changed here.

    Where branches are only sent, that happens after a publish, which says so with `sent_only`.
    """
    if not project.remote_url or not (project.remote_pull or sent_only):
        return

    def start() -> None:
        try:
            # One id for all, so that no two of them work on the same project at once.
            temporal.workflow_start(
                "remote_sync", str(project.id), False, id=sync_id(project), pool=temporal.GIT, fair=project.space
            )
        except ApplicationError as error:
            # What was changed here is saved. The next look comes in a few minutes.
            logger.warning("sync with the git host could not start", project=project.slug, error=error.message)

    transaction.on_commit(start)


def remote_sync_now(*, project: Project) -> None:
    """Bring both sides together and wait for it. What could not be done before is tried again."""
    # One that goes on already may have begun before the last change here, and tries nothing again.
    temporal.workflow_wait(sync_id(project), timeout=120)
    temporal.workflow_run(
        "remote_sync", str(project.id), True, id=sync_id(project), pool=temporal.GIT, timeout=120, fair=project.space
    )
    project.refresh_from_db()


def sync_id(project: Project) -> str:
    return f"remote-sync:{project.id}"


@transaction.atomic
def remote_forget(*, project: Project) -> None:
    """Start anew with a git host. What was the same with another one says nothing about this one, and a branch that
    is missing there was not deleted there."""
    project.remote_branches.all().delete()
    for prefix in (repositories.AGREED, repositories.INCOMING):
        for name in repositories.heads_under(project.folder, prefix):
            repositories.head_set(project.folder, f"{prefix}{name}", None)
