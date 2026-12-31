"""The files of SharePoint and OneDrive as a file system, over Microsoft Graph."""

import os
from functools import cached_property
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import quote, unquote, urlsplit

import httpx
from fsspec import AbstractFileSystem

from datenstrecke.connections.types.hiding import IN_ADDRESS
from datenstrecke.connections.types.service import JsonService, ServiceRefusal
from datenstrecke.connections.types.web import PASSING, SignedTransport
from datenstrecke.core.exceptions import DefinitionError, StepError
from datenstrecke.core.messages import suggest

FIELDS = "id,name,size,eTag,cTag,lastModifiedDateTime,file,folder,package"
PART = 32 * 320 * 1024
"""Bytes in one request: 10 MiB. Microsoft takes only multiples of 320 KiB, and up to here a file in one go."""
BUSY = {423, 509}
"""What passes, besides what does for every service. 423 is a file that somebody has open."""


class GraphTransport(SignedTransport):
    """Graph hands out addresses of files that need no sign-in, because they hold one. Only their host is shown."""

    def shown(self, url: httpx.URL) -> httpx.URL:
        if (url.scheme, url.netloc) == (self.base.scheme, self.base.netloc) or url in self.blanked:
            return super().shown(url)
        found = httpx.URL(f"{url.scheme}://{url.netloc.decode()}/{IN_ADDRESS}{len(self.blanked) + 1}")
        self.blanked[found] = url
        return found


class GraphFileSystem(AbstractFileSystem):
    """The files of one library. Every name starts with a slash, which is the library itself."""

    root_marker = "/"
    # What was there a moment ago says nothing about now.
    cachable = False

    def __init__(self, service: JsonService, site: str, library: str) -> None:
        super().__init__()
        self.service, self.site, self.library = service, site, library

    # -------------------------------------------------------------- the library

    @cached_property
    def drive(self) -> str:
        """The address of the library, which Graph calls a drive."""
        place = urlsplit(self.site)
        path = quote(unquote(place.path).strip("/"))
        try:
            site = self.service.ask(f"sites/{place.netloc}:/{path}" if path else f"sites/{place.netloc}")["id"]
            if not self.library:
                return f"drives/{self.service.ask(f'sites/{site}/drive', {'$select': 'id'})['id']}"
            drives = self.service.ask(f"sites/{site}/drives", {"$select": "id,name,webUrl"})["value"]
        except ServiceRefusal as refusal:
            raise self.explained(refusal) from None
        # The library that is called Documents has the address Shared Documents.
        known = {unquote(urlsplit(drive["webUrl"]).path).rpartition("/")[2]: drive["id"] for drive in drives}
        known |= {drive["name"]: drive["id"] for drive in drives}
        found = next((known[name] for name in known if name.casefold() == self.library.casefold()), None)
        if found is None:
            names = [drive["name"] for drive in drives]
            advice = suggest(self.library, names, f". It has {', '.join(names)}" if names else "")
            raise DefinitionError(f"{self.site} has no library {self.library}{advice}", field="connection")
        return f"drives/{found}"

    def explained(self, refusal: ServiceRefusal) -> DefinitionError:
        if refusal.status == 404:
            advice = "Enter the address of the site alone, without the library"
            return DefinitionError(f"There is no site at {self.site}. {advice}", field="connection")
        if refusal.status in (401, 403):
            advice = "An administrator has to grant the app Sites.Selected, and the role read or write on this site"
            return DefinitionError(f"{refusal}. {advice}", field="connection")
        return refusal

    def address(self, path: str, part: str = "") -> str:
        """Of a file or a folder, or of a part of it such as its content."""
        name = quote(path.strip("/"))
        item = f"{self.drive}/root:/{name}:" if name else f"{self.drive}/root"
        return f"{item}/{part}" if part else item.removesuffix(":")

    def ask(self, path: str, part: str = "", params: dict[str, Any] | None = None, **options: Any) -> Any:
        try:
            return self.service.ask(self.address(path, part), params, **options)
        except ServiceRefusal as refusal:
            raise self.failure(refusal, path) from None

    def failure(self, refusal: ServiceRefusal, path: str) -> Exception:
        if refusal.status == 404:
            return FileNotFoundError(path)
        return ConnectionError(refusal.message) if refusal.status in BUSY else self.explained(refusal)

    # -------------------------------------------------------------- what is there

    def described(self, item: dict[str, Any], name: str) -> dict[str, Any]:
        """An entry as fsspec wants it. The `cTag` changes with the content, and the `eTag` with a comment as well."""
        kind = "file" if "file" in item else "directory" if "folder" in item or "package" in item else "other"
        tag, time = item.get("cTag") or item.get("eTag"), item.get("lastModifiedDateTime")
        return {"name": name, "type": kind, "size": item.get("size"), "etag": tag, "mtime": time}

    def info(self, path: str, **_: Any) -> dict[str, Any]:
        return self.described(self.ask(path, params={"$select": FIELDS}), f"/{path.strip('/')}")

    def exists(self, path: str, **_: Any) -> bool:
        """By itself, fsspec takes every error for a file that is not there."""
        try:
            self.info(path)
        except FileNotFoundError:
            return False
        return True

    def ls(self, path: str, detail: bool = True, **_: Any) -> list[Any]:
        name, items = f"/{path.strip('/')}", []
        page = self.ask(path, "children", {"$select": FIELDS})
        while True:
            items += page["value"]
            if not (more := page.get("@odata.nextLink")):
                break
            page = self.service.ask(more)
        # A server decides what it lists, but not where that ends up on this machine.
        items = [item for item in items if "/" not in item["name"] and item["name"] not in (".", "..")]
        inside = [self.described(item, f"{name.rstrip('/')}/{item['name']}") for item in items]
        inside = [item for item in inside if item["type"] != "other"]
        if not inside and (own := self.info(path))["type"] == "file":
            inside = [own]
        return sorted(inside, key=lambda item: item["name"]) if detail else sorted(item["name"] for item in inside)

    def walk(
        self, path: str, maxdepth: int | None = None, topdown: bool = True, on_error: Any = None, **options: Any
    ) -> Any:
        """All that is deeper. By itself, fsspec takes every error for an empty folder."""
        return super().walk(path, maxdepth, topdown, on_error or raised_unless_missing, **options)

    # -------------------------------------------------------------- there and back

    def hidden(self, place: str) -> str:
        """An address that needs no sign-in, as it may be written down. The transport knows what it stands for."""
        return str(self.service.web.transport.shown(httpx.URL(place)))

    def get_file(self, rpath: str, lpath: Any = None, callback: Any = None, outfile: Any = None, **_: Any) -> None:
        """Piece by piece, because a file can be larger than the memory. Graph only says where it is."""
        place = self.ask(rpath).get("@microsoft.graph.downloadUrl")
        if not place:
            raise StepError(
                f"{rpath}: Microsoft does not let the app download it. A rule of the organization can say so"
            )
        try:
            with self.service.web.client.stream("GET", self.hidden(place)) as answer:
                if answer.status_code >= 400:
                    text = f"{rpath}: {answer.url.host} answered {answer.status_code} {answer.reason_phrase}"
                    raise ConnectionError(text) if answer.status_code in PASSING else StepError(text)
                with open(lpath, "wb") as file:
                    for piece in answer.iter_bytes():
                        file.write(piece)
        except httpx.TransportError as error:
            raise ConnectionError(f"{rpath}: {error or type(error).__name__}") from None

    def put_file(self, lpath: Any, rpath: str, callback: Any = None, mode: str = "overwrite", **_: Any) -> None:
        """In one go, or a large file in parts. It gets its name only when all of it is there."""
        size = os.stat(lpath).st_size
        with open(lpath, "rb") as file:
            if size <= PART:
                self.ask(rpath, "content", method="PUT", body=file.read())
                return
            item = {"@microsoft.graph.conflictBehavior": "replace"}
            session = self.ask(rpath, "createUploadSession", method="POST", body={"item": item})
            place = self.hidden(session["uploadUrl"])
            for start in range(0, size, PART):
                part = file.read(PART)
                self.put_part(rpath, place, part, f"bytes {start}-{start + len(part) - 1}/{size}")

    def put_part(self, rpath: str, place: str, part: bytes, area: str) -> None:
        try:
            self.service.answered(place, method="PUT", body=part, headers={"Content-Range": area})
        except ServiceRefusal as refusal:
            # The answer to the first attempt got lost, but not the bytes.
            if refusal.status == 416:
                return
            # The upload is gone, and has to start again.
            raise (
                ConnectionError(refusal.message) if refusal.status == 404 else self.failure(refusal, rpath)
            ) from None

    def makedirs(self, path: str, exist_ok: bool = False) -> None:
        """Folder by folder, because Graph makes only one at a time."""
        name = PurePosixPath(f"/{path.strip('/')}")
        for folder in [*reversed(name.parents), name][1:]:
            if self.exists(str(folder)):
                continue
            item = {"name": folder.name, "folder": {}, "@microsoft.graph.conflictBehavior": "fail"}
            try:
                self.ask(str(folder.parent), "children", method="POST", body=item)
            except ServiceRefusal as refusal:
                # Somebody else has made it in the meantime.
                if refusal.status != 409:
                    raise


def raised_unless_missing(error: OSError) -> None:
    if not isinstance(error, FileNotFoundError):
        raise error
