from urllib.parse import urlsplit

import pygit2
import structlog
from django.utils import timezone

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects import repositories
from datenstrecke.projects.models import Project

logger = structlog.get_logger(__name__)


def remote_check(url: str) -> None:
    """Only addresses on the network. A path or file:// would read the server's own disk."""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise ApplicationError("Give an https address without a user name or password", code="remote_url")


def remote_push(*, project: Project) -> None:
    """Copy the branches to the connected git host. A failure is shown in the settings and stops nothing."""
    if not project.remote_url:
        return
    try:
        repositories.repository_push(project.slug, project.remote_url, project.remote_token)
        project.remote_synced_at, project.remote_error = timezone.now(), ""
    except pygit2.GitError as error:
        project.remote_error = str(error)[:500]
        logger.warning("push to the git host failed", project=project.slug, error=project.remote_error)
    project.save(update_fields=["remote_synced_at", "remote_error", "updated_at"])
