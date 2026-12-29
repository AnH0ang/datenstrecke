from functools import cached_property
from typing import Any
from urllib.parse import quote

import httpx
from mcp.server.mcpserver.exceptions import ToolError


class Api:
    """The HTTP API of a server, for the one project that a token works in."""

    def __init__(self, url: str, token: str, transport: httpx.BaseTransport | None = None) -> None:
        # A check or a preview waits up to two minutes for a worker.
        self.http = httpx.Client(
            base_url=f"{url.rstrip('/')}/api/v1/",
            headers={"Authorization": f"Bearer {token}"},
            timeout=150,
            transport=transport,
        )

    def ask(self, method: str, *address: str, query: dict[str, Any] | None = None, body: Any = None) -> httpx.Response:
        """An answer of the server. A refusal becomes the text of a failed tool, so that the agent can react to it."""
        if {"", ".", ".."} & set(address):
            raise ToolError(f"{'/'.join(address)} is not a valid name or path")
        path = "/".join(quote(part, safe="") for part in address)
        try:
            response = self.http.request(method, path, params=query, json=body)
        except httpx.TransportError as error:
            raise ToolError(f"Cannot reach {self.http.base_url}: {error}") from error
        if response.is_success:
            return response
        if "application/json" not in response.headers.get("Content-Type", ""):
            raise ToolError(f"The server answered {response.status_code} {response.reason_phrase}")
        raise ToolError(told(response.json()))

    def overview(self) -> dict[str, Any]:
        """The project with the health of `prod`. The server lists only the project of the token."""
        projects = self.ask("GET", "projects").json()["projects"]
        if not projects:
            raise ToolError("The token sees no project. It needs the scope project:read")
        return projects[0]

    @cached_property
    def project(self) -> str:
        return self.overview()["slug"]

    def get(self, *address: str, **query: Any) -> Any:
        """Read something of the project."""
        return self.ask("GET", "projects", self.project, *address, query=query).json()

    def post(self, *address: str, body: dict[str, Any] | None = None, **query: Any) -> Any:
        """Do something in the project."""
        return self.ask("POST", "projects", self.project, *address, query=query, body=body or {}).json()

    def put(self, *address: str, body: dict[str, Any], **query: Any) -> Any:
        """Give something in the project a new state."""
        return self.ask("PUT", "projects", self.project, *address, query=query, body=body).json()


def told(answer: dict[str, Any]) -> str:
    """The reason of a refusal, and then each of the things that are wrong."""
    reasons = [f"{answer['code']}: {answer['message']}"]
    for detail in answer.get("details") or []:
        subject = f"{detail['subject']}: " if detail.get("subject") else ""
        reasons.append(f"{detail['code']}: {subject}{detail['message']}")
    for field, messages in (answer.get("errors") or {}).items():
        reasons += [f"{field}: {message}" for message in messages]
    return "\n".join(reasons)
