from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, ClassVar, Literal
from urllib.parse import urlsplit

import httpx

from datenstrecke.integrations.outgoing import address_check, proxy_get

NAME = "datenstrecke"
"""What the check is called on the git host. A rule of a branch there can name it."""


@dataclass(frozen=True)
class Verdict:
    """What the git host shows beside a commit, and so on its pull request."""

    state: Literal["pending", "success", "failure"]
    text: str
    link: str = ""


class BaseHost(ABC):
    """A git host with an API for the checks of a commit."""

    registry: ClassVar[dict[str, type["BaseHost"]]] = {}
    kind: ClassVar[str]
    """As in `Project.RemoteKind`."""
    known: ClassVar[tuple[str, ...]] = ()
    """The public hosts, which need no setting."""
    longest: ClassVar[int] = 140
    """How many letters a text may have."""

    def __init_subclass__(cls) -> None:
        cls.registry[cls.kind] = cls

    def __init__(self, url: str, token: str) -> None:
        parts = urlsplit(url)
        self.origin, self.token = f"{parts.scheme}://{parts.netloc}", token
        self.path = parts.path.strip("/").removesuffix(".git")

    @property
    def page(self) -> str:
        """The repository in a browser."""
        return f"{self.origin}/{self.path}"

    @abstractmethod
    def verdict_send(self, commit: str, verdict: Verdict) -> None:
        """An `OSError` or an error of httpx says why it did not arrive."""

    @abstractmethod
    def pull_request_url(self, branch: str) -> str:
        """Where a person opens a pull request for a branch."""

    def post(self, url: str, body: dict[str, Any], headers: dict[str, str]) -> None:
        address_check(url)
        response = httpx.post(url, json=body, headers=headers, timeout=10, proxy=proxy_get())
        if response.is_error:
            # The body is of the host and can quote what was sent, so it stays out.
            raise OSError(f"{urlsplit(url).hostname} answered {response.status_code} {response.reason_phrase}")
