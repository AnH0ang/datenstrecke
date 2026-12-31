from typing import Any
from urllib.parse import urlsplit

import pygit2
import structlog
from django.utils import timezone
from django.utils.translation import gettext_noop as _

from datenstrecke.common.services import model_update
from datenstrecke.core.exceptions import ApplicationError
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


def remote_push(*, project: Project) -> None:
    """Copy the branches to the connected git host. A failure is shown in the settings and stops nothing."""
    if not project.remote_url:
        return
    data: dict[str, Any] = {"remote_error": ""}
    try:
        repositories.repository_push(project.folder, project.remote_url, project.remote_token)
        data["remote_synced_at"] = timezone.now()
    except pygit2.GitError as error:
        data["remote_error"] = str(error)[:500]
        logger.warning("push to the git host failed", project=project.slug, error=data["remote_error"])
    model_update(instance=project, fields=["remote_synced_at", "remote_error"], data=data)
