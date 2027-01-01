"""The git hosts that show the check of a branch on its pull request.

A new one is a new file with one class, and an entry in `HOSTS`.
"""

from urllib.parse import urlsplit

from datenstrecke.projects.hosts.base import BaseHost, Verdict
from datenstrecke.projects.hosts.gitea import Gitea
from datenstrecke.projects.hosts.github import GitHub
from datenstrecke.projects.hosts.gitlab import GitLab
from datenstrecke.projects.models import Project

__all__ = ["BaseHost", "Verdict", "host_of"]

HOSTS: dict[str, type[BaseHost]] = {
    Project.RemoteKind.GITHUB: GitHub,
    Project.RemoteKind.GITLAB: GitLab,
    Project.RemoteKind.GITEA: Gitea,
}


def host_of(project: Project) -> BaseHost | None:
    """The host that a project is connected to. None for one whose API nobody knows."""
    if not project.remote_url or project.remote_kind == Project.RemoteKind.NONE:
        return None
    if project.remote_kind == Project.RemoteKind.AUTO:
        name = urlsplit(project.remote_url).hostname or ""
        host = next((host for host in HOSTS.values() if name in host.known), None)
    else:
        host = HOSTS[project.remote_kind]
    return host(project.remote_url, project.remote_token or "") if host else None
