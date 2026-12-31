from typing import ClassVar
from urllib.parse import quote

from datenstrecke.projects.hosts.base import NAME, BaseHost, Verdict


class GitHub(BaseHost):
    kind: ClassVar[str] = "github"
    known: ClassVar[tuple[str, ...]] = ("github.com",)

    @property
    def api(self) -> str:
        """An Enterprise Server has its API below its own address."""
        return "https://api.github.com" if self.origin == "https://github.com" else f"{self.origin}/api/v3"

    def verdict_send(self, commit: str, verdict: Verdict) -> None:
        body = {"state": verdict.state, "context": NAME, "description": verdict.text[: self.longest]}
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json"}
        address = f"{self.api}/repos/{self.path}/statuses/{commit}"
        self.post(address, {**body, **({"target_url": verdict.link} if verdict.link else {})}, headers)

    def pull_request_url(self, branch: str) -> str:
        return f"{self.page}/compare/main...{quote(branch)}?expand=1"
