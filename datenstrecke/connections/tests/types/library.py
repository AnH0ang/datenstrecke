"""A stand-in for Microsoft Graph, with the addresses and the answers that its documentation shows."""

import hashlib
import json
import shutil
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, unquote

import pytest

from datenstrecke.connections.tests.types.web_service import Service, serving
from datenstrecke.connections.types import sharepoint

SITE = "https://contoso.sharepoint.com/sites/Finance"
GRAPH = "/v1/graph"


@dataclass
class Library:
    """The default library of a site is in `root`, and `Archive` beside it is another one."""

    service: Service
    root: Path
    secret: str = "hush-hush"
    page: int = 2
    """Entries in one answer at most."""
    granted: int = 0
    refusal: Any = None
    """An answer in the place of every other one, but the one for a token."""
    uploads: dict[str, tuple[Path, bytearray]] = field(default_factory=dict)
    lost: int = 0
    """How many answers to a part of an upload get lost, although the part has arrived."""

    def asked(self, method: str, end: str = "") -> int:
        return sum(verb == method and unquote(path).endswith(end) for verb, path, _, _ in self.service.asked)

    def answer(self, path: str, params: dict[str, Any], headers: dict[str, str]) -> Any:
        method, body = self.service.asked[-1][0], self.service.bodies[-1]
        if path == "/v1/contoso.com/oauth2/v2.0/token":
            return self.token(body, headers)
        if path.startswith("/v1/hush/"):
            # These addresses are their own key. With a sign-in, Microsoft refuses them.
            assert "authorization" not in headers
            assert params == {"tempauth": "hush"}
            name = unquote(path.removeprefix("/v1/hush/"))
            return self.part(name, body, headers) if method == "PUT" else (200, (self.root / name).read_bytes(), {})
        assert path.startswith(GRAPH)
        if headers.get("authorization") != f"Bearer tok-hush-{self.granted}":
            return self.error(401, f"Access token {headers.get('authorization')} is empty or expired.")
        if self.refusal:
            return self.refusal
        return self.graph(method, unquote(path.removeprefix(f"{GRAPH}/")), params, body)

    def error(self, status: int, message: str, **headers: str) -> Any:
        return status, {"error": {"code": "refused", "message": message}}, headers

    def token(self, body: bytes, headers: dict[str, str]) -> Any:
        form = {name: values[0] for name, values in parse_qs(body.decode()).items()}
        assert form["scope"] == "https://graph.microsoft.com/.default"
        if form.get("client_secret") != self.secret:
            told = f"AADSTS7000215: Invalid client secret provided: {form.get('client_secret')}"
            return 401, {"error": "invalid_client", "error_description": told}, {}
        self.granted += 1
        return {"access_token": f"tok-hush-{self.granted}", "expires_in": 3599, "token_type": "Bearer"}

    def graph(self, method: str, path: str, params: dict[str, Any], body: bytes) -> Any:
        base = SITE.partition("/sites/")[0]
        drives = [
            {"id": "b!1", "name": "Documents", "webUrl": f"{SITE}/Shared%20Documents"},
            {"id": "b!2", "name": "Archive", "webUrl": f"{SITE}/Archive"},
        ]
        match path.split("/"):
            case ["sites", "contoso.sharepoint.com:", "sites", "Finance"]:
                return {"id": "contoso.sharepoint.com,1,2", "webUrl": SITE}
            case ["sites", "contoso.sharepoint.com"]:
                return {"id": "contoso.sharepoint.com,0,0", "webUrl": base}
            case ["sites", "contoso.sharepoint.com,1,2" | "contoso.sharepoint.com,0,0", "drive"]:
                return drives[0]
            case ["sites", "contoso.sharepoint.com,1,2", "drives"]:
                return {"value": drives}
            case ["drives", ("b!1" | "b!2") as drive, *rest]:
                root = self.root if drive == "b!1" else self.root.parent / "archive"
                return self.item(method, root, "/".join(rest), params, body)
        return self.error(404, "The resource could not be found.")

    def item(self, method: str, root: Path, path: str, params: dict[str, Any], body: bytes) -> Any:
        """`root`, `root/children`, `root:/a/b.csv` or `root:/a:/children`."""
        if path.startswith("root:/"):
            name, _, part = path.removeprefix("root:/").partition(":/")
        else:
            name, part = "", path.removeprefix("root").strip("/")
        place = root / name
        match method, part:
            case "PUT", "content":
                return self.store(place, body)
            case "POST", "createUploadSession":
                assert json.loads(body) == {"item": {"@microsoft.graph.conflictBehavior": "replace"}}
                self.uploads[name] = (place, bytearray())
                return {"uploadUrl": self.preauthenticated(name)}
        if not place.exists():
            return self.error(404, "The resource could not be found.")
        match method, part:
            case "GET", "":
                return self.described(place, name)
            case "GET", "children":
                start = int(params.get("$skiptoken", 0))
                inside = sorted(place.iterdir(), key=lambda item: item.name.lower())
                items = [self.described(item, f"{name}/{item.name}") for item in inside[start : start + self.page]]
                more = start + self.page < len(inside)
                link = f"{self.service.url}/graph/drives/b!1/{path}?$skiptoken={start + self.page}"
                return {"value": items, **({"@odata.nextLink": link} if more else {})}
            case "POST", "children":
                given = json.loads(body)
                assert given["@microsoft.graph.conflictBehavior"] == "fail"
                if (place / given["name"]).exists():
                    return self.error(409, "The specified item name already exists.")
                (place / given["name"]).mkdir()
                return 201, self.described(place / given["name"], ""), {}
        raise AssertionError(f"{method} {path}")

    def described(self, place: Path, name: str) -> dict[str, Any]:
        found = {"id": name, "name": place.name, "lastModifiedDateTime": "2026-12-31T00:00:00Z"}
        if place.is_dir():
            return {**found, "size": 0, "folder": {"childCount": 0}}
        tag = hashlib.md5(place.read_bytes()).hexdigest()
        found |= {"size": place.stat().st_size, "cTag": f'"c:{tag}"', "eTag": "changes with a comment too"}
        return {**found, "file": {}, "@microsoft.graph.downloadUrl": self.preauthenticated(name.strip("/"))}

    def preauthenticated(self, name: str) -> str:
        """On another host than Graph, as at Microsoft."""
        return f"{self.service.url.replace('127.0.0.1', 'localhost')}/hush/{quote(name)}?tempauth=hush"

    def store(self, place: Path, content: bytes) -> Any:
        if not place.parent.exists():
            return self.error(409, "The parent folder does not exist.")
        place.write_bytes(content)
        return 201, {"name": place.name}, {}

    def part(self, name: str, body: bytes, headers: dict[str, str]) -> Any:
        if name not in self.uploads:
            return self.error(404, "The upload session was not found")
        place, content = self.uploads[name]
        area, _, size = headers["content-range"].removeprefix("bytes ").partition("/")
        first, last = map(int, area.split("-"))
        assert len(body) == last - first + 1
        if first < len(content):
            return self.error(416, "The fragment has already been received")
        assert first == len(content)
        content += body
        if self.lost:
            self.lost -= 1
            return self.error(503, "Try later")
        if len(content) == int(size):
            del self.uploads[name]
            return self.store(place, bytes(content))
        return 202, {"nextExpectedRanges": [f"{len(content)}-"]}, {}


@contextmanager
def opened(root: Path, patch: pytest.MonkeyPatch) -> Generator[Library]:
    (root.parent / "archive").mkdir()
    with serving() as service:
        found = Library(service, root)
        service.answer = found.answer
        patch.setattr(sharepoint, "SERVICE", f"{service.url}/graph")
        patch.setattr(sharepoint, "SIGN_IN", service.url)
        # It is kept for each connection, and another test can have had the same one.
        sharepoint.connected.cache_clear()
        yield found
    shutil.rmtree(root.parent / "archive")
