"""The git hosts that show the check of a branch on its pull request."""

from urllib.parse import urlsplit

from datenstrecke.projects.hosts import gitea, github, gitlab
from datenstrecke.projects.hosts.base import BaseHost, Verdict
from datenstrecke.projects.models import Project

__all__ = ["BaseHost", "Verdict", "gitea", "github", "gitlab", "host_of"]


def host_of(project: Project) -> BaseHost | None:
    """The host that a project is connected to. None for one whose API nobody knows."""
    if not project.remote_url or project.remote_kind == Project.RemoteKind.NONE:
        return None
    name = urlsplit(project.remote_url).hostname or ""
    kinds = BaseHost.registry.values()
    found = next((kind for kind in kinds if project.remote_kind == kind.kind), None)
    found = found or next((kind for kind in kinds if name in kind.known), None)
    return found(project.remote_url, project.remote_token or "") if found else None
