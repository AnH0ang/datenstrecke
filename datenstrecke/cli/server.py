"""What the commands that talk to a server share: where it is, and how its API is asked."""

import os
from pathlib import Path
from typing import Any

from django.core.management.base import CommandError, CommandParser

from datenstrecke.flows.flow import MANIFEST
from datenstrecke.projects.local import LocalProject, root_find


def server_arguments(parser: CommandParser) -> None:
    parser.add_argument("--url", default=os.environ.get("DATENSTRECKE_URL", ""), help="Address of the server")
    parser.add_argument("--token", default=os.environ.get("DATENSTRECKE_TOKEN", ""), help="A token, dst_…")


def server_known(options: dict[str, Any]) -> tuple[str, str]:
    """The address and the token, which a command needs before it can ask anything."""
    if not (options["url"] and options["token"]):
        raise CommandError("Give --url and --token, or set DATENSTRECKE_URL and DATENSTRECKE_TOKEN")
    return options["url"], options["token"]


def project_key(folder: Path) -> str:
    """The name of the project on a server."""
    project = LocalProject(root_find(folder)).load()
    if not project.manifest:
        raise CommandError(f"{MANIFEST} is not valid")
    return project.manifest.project


def remote(url: str, token: str, path: str, body: dict[str, Any] | None = None) -> Any:
    """Ask the API of a server. A body makes it a POST."""
    import httpx

    try:
        response = httpx.request(
            "GET" if body is None else "POST",
            f"{url.rstrip('/')}/api/v1/{path}",
            json=body,
            headers={"Authorization": f"Bearer {token}"},
            timeout=60,
        )
    except httpx.TransportError as error:
        raise CommandError(f"Cannot reach {url}: {error}") from error
    if response.is_error:
        known = "application/json" in response.headers.get("Content-Type", "")
        detail = response.json()["errors"][0]["detail"] if known else response.reason_phrase
        raise CommandError(f"The server answered {response.status_code}: {detail}")
    return response.json()
