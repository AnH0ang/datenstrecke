from typing import ClassVar
from urllib.parse import quote

from datenstrecke.projects.hosts.base import NAME, BaseHost, Verdict


class Gitea(BaseHost):
    """Gitea, and Forgejo, which has the same API."""

    kind: ClassVar[str] = "gitea"
    known: ClassVar[tuple[str, ...]] = ("gitea.com", "codeberg.org")

    def verdict_send(self, commit: str, verdict: Verdict) -> None:
        # An installation can be below a path, so everything before the owner belongs to its address.
        place, _, name = self.path.rpartition("/")
        root, _, owner = place.rpartition("/")
        base = f"{self.origin}/{root}" if root else self.origin
        body = {"state": verdict.state, "context": NAME, "description": verdict.text[: self.longest]}
        address = f"{base}/api/v1/repos/{owner}/{name}/statuses/{commit}"
        link = {"target_url": verdict.link} if verdict.link else {}
        self.post(address, {**body, **link}, {"Authorization": f"token {self.token}"})

    def pull_request_url(self, branch: str) -> str:
        return f"{self.page}/compare/main...{quote(branch)}"
