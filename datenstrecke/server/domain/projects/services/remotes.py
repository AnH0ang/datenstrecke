from urllib.parse import urlsplit

import pygit2
import structlog
from litestar.concurrency import sync_to_thread

from datenstrecke.server.db import models as m
from datenstrecke.server.db.base import now
from datenstrecke.server.integrations import repositories
from datenstrecke.server.lib.exceptions import ApplicationError

logger = structlog.get_logger(__name__)


def remote_check(url: str) -> None:
    """Only addresses on the network. A path or file:// would read the server's own disk."""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise ApplicationError("Give an https address without a user name or password", code="remote_url")


async def remote_push(project: m.Project, token: str | None) -> None:
    """Copy the branches to the connected git host. A failure is shown in the settings and stops nothing."""
    if not project.remote_url:
        return
    try:
        await sync_to_thread(repositories.repository_push, project.slug, project.remote_url, token)
        project.remote_error, project.remote_synced_at = "", now()
    except pygit2.GitError as error:
        project.remote_error = str(error)[:500]
        logger.warning("push to the git host failed", project=project.slug, error=project.remote_error)
