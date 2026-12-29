"""WebDAV as a file system: what Nextcloud, ownCloud and many other servers speak, over the client of `rest`."""

from pathlib import PurePosixPath
from typing import Any
from urllib.parse import quote, unquote, urlsplit
from xml.etree import ElementTree

import httpx
from fsspec import AbstractFileSystem

from datenstrecke.connections.types.web import SignedTransport
from datenstrecke.core.exceptions import DefinitionError, StepError

ASKED = b"""<?xml version="1.0" encoding="utf-8"?>
<d:propfind xmlns:d="DAV:"><d:prop>
<d:resourcetype/><d:getcontentlength/><d:getlastmodified/><d:getetag/>
</d:prop></d:propfind>"""
PASSING = {423, 429, 500, 502, 503, 504}
"""What it answers when the same can work a moment later. 423 is a file that somebody else is writing."""


class DavFileSystem(AbstractFileSystem):
    """The files below an address. Every name starts with a slash, which is the folder of the address itself."""

    root_marker = "/"
    # What was there a moment ago says nothing about now.
    cachable = False

    def __init__(self, url: str, authorization: str, timeout: float) -> None:
        super().__init__()
        self.url = url.rstrip("/")
        self.root = unquote(urlsplit(self.url).path).strip("/")
        transport = SignedTransport(httpx.URL(self.url), {"Authorization": authorization}, {})
        self.client = httpx.Client(transport=transport, timeout=timeout)

    def address(self, path: str) -> str:
        return f"{self.url}/{quote(path.strip('/'))}"

    def ask(self, method: str, path: str, **options: Any) -> httpx.Response:
        try:
            answer = self.client.request(method, self.address(path), **options)
        except httpx.TransportError as error:
            raise ConnectionError(f"{self.address(path)}: {error or type(error).__name__}") from None
        self.accept(answer, path)
        return answer

    def accept(self, answer: httpx.Response, path: str) -> None:
        """A refusal as an error that says what to change, or as one that is worth another try."""
        status, told = answer.status_code, f"{answer.url} answered {answer.status_code} {answer.reason_phrase}"
        if status == 404:
            raise FileNotFoundError(path)
        if answer.is_redirect:
            place = urlsplit(answer.headers.get("location", ""))
            where = f"{place.scheme}://{place.netloc}{place.path}" if place.netloc else place.path
            raise DefinitionError(f"{told} and leads to {where}. Enter that address", field="connection")
        if status == 401:
            advice = "Check the user and the password. A Nextcloud with a second factor needs an app password"
            raise DefinitionError(f"{told}. {advice}", field="connection")
        if status in (405, 501):
            raise DefinitionError(f"{told}. This is not the address of WebDAV", field="connection")
        if status in PASSING:
            raise ConnectionError(told)
        if status >= 400:
            reason = "There is no space left" if status == 507 else "The server does not allow it"
            raise StepError(f"{told}. {reason}")

    def look(self, path: str, depth: int) -> list[dict[str, Any]]:
        """What the server says about a path, and about what is in it."""
        headers = {"Depth": str(depth), "Content-Type": "application/xml"}
        answer = self.ask("PROPFIND", path, content=ASKED, headers=headers)
        try:
            tree = ElementTree.fromstring(answer.content)
        except ElementTree.ParseError:
            tree = None
        if answer.status_code != 207 or tree is None:
            message = f"{answer.url} does not speak WebDAV. Enter the address that the server shows for it"
            raise DefinitionError(message, field="connection")
        return [self.described(item) for item in tree.iterfind("{DAV:}response")]

    def described(self, item: ElementTree.Element) -> dict[str, Any]:
        """An entry as fsspec wants it. Only what is there counts, because a server lists what it does not know too."""
        found: dict[str, Any] = {"name": self.name_of(item.findtext("{DAV:}href") or ""), "type": "file", "size": None}
        for part in item.iterfind("{DAV:}propstat"):
            values = part.find("{DAV:}prop")
            if values is None or " 200" not in (part.findtext("{DAV:}status") or " 200"):
                continue
            if values.find("{DAV:}resourcetype/{DAV:}collection") is not None:
                found["type"] = "directory"
            if (size := values.findtext("{DAV:}getcontentlength") or "").strip().isdecimal():
                found["size"] = int(size)
            found["etag"] = (values.findtext("{DAV:}getetag") or "").strip()
            found["mtime"] = (values.findtext("{DAV:}getlastmodified") or "").strip()
        return found

    def name_of(self, href: str) -> str:
        """The name of an address in an answer, which is a whole one or only its path."""
        path = unquote(urlsplit(href).path).strip("/")
        return f"/{path.removeprefix(self.root).strip('/')}"

    def info(self, path: str, **_: Any) -> dict[str, Any]:
        found = self.look(path, 0)
        if not found:
            raise FileNotFoundError(path)
        return {**found[0], "name": f"/{path.strip('/')}"}

    def ls(self, path: str, detail: bool = True, **_: Any) -> list[Any]:
        name, found = f"/{path.strip('/')}", self.look(path, 1)
        # A server decides what it lists, but not where that ends up on this machine.
        inside = [item for item in found if item["name"] != name and str(PurePosixPath(item["name"]).parent) == name]
        inside = [item for item in inside if PurePosixPath(item["name"]).name != ".."]
        if not inside:
            inside = [{**item, "name": name} for item in found if item["type"] == "file"][:1]
        return sorted(inside, key=lambda item: item["name"]) if detail else sorted(item["name"] for item in inside)

    def cat_file(self, path: str, start: int | None = None, end: int | None = None, **_: Any) -> bytes:
        return self.ask("GET", path).content[start:end]

    def get_file(self, rpath: str, lpath: Any = None, callback: Any = None, outfile: Any = None, **_: Any) -> None:
        """Piece by piece, because a file can be larger than the memory."""
        try:
            with self.client.stream("GET", self.address(rpath)) as answer:
                self.accept(answer, rpath)
                with open(lpath, "wb") as file:
                    for piece in answer.iter_bytes():
                        file.write(piece)
        except httpx.TransportError as error:
            raise ConnectionError(f"{self.address(rpath)}: {error or type(error).__name__}") from None

    def put_file(self, lpath: Any, rpath: str, callback: Any = None, mode: str = "overwrite", **_: Any) -> None:
        with open(lpath, "rb") as file:
            self.ask("PUT", rpath, content=file)

    def makedirs(self, path: str, exist_ok: bool = False) -> None:
        """Folder by folder, because a server makes only one at a time."""
        name = PurePosixPath(f"/{path.strip('/')}")
        for folder in map(str, [*reversed(name.parents), name]):
            if folder != "/" and not self.exists(folder):
                self.ask("MKCOL", folder)
