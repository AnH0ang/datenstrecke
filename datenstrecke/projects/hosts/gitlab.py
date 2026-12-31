from typing import ClassVar
from urllib.parse import quote, urlencode

from datenstrecke.projects.hosts.base import NAME, BaseHost, Verdict

STATES = {"pending": "running", "success": "success", "failure": "failed"}


class GitLab(BaseHost):
    kind: ClassVar[str] = "gitlab"
    known: ClassVar[tuple[str, ...]] = ("gitlab.com",)
    longest: ClassVar[int] = 255

    def verdict_send(self, commit: str, verdict: Verdict) -> None:
        body = {"state": STATES[verdict.state], "name": NAME, "description": verdict.text[: self.longest]}
        address = f"{self.origin}/api/v4/projects/{quote(self.path, safe='')}/statuses/{commit}"
        # A link that is too long would lose the whole status.
        link = {"target_url": verdict.link} if verdict.link and len(verdict.link) <= self.longest else {}
        self.post(address, {**body, **link}, {"PRIVATE-TOKEN": self.token})

    def pull_request_url(self, branch: str) -> str:
        chosen = {"merge_request[source_branch]": branch, "merge_request[target_branch]": "main"}
        return f"{self.page}/-/merge_requests/new?{urlencode(chosen)}"
