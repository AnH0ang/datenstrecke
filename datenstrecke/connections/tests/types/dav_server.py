"""A small WebDAV server for tests, on a free port of this machine. Its answers are written as Nextcloud writes them."""

import hashlib
from base64 import b64encode
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from typing import Any
from urllib.parse import quote, unquote, urlsplit
from xml.sax.saxutils import escape

PREFIX = "/remote.php/dav/files/etl@example.com"


@dataclass
class Cloud:
    root: Path
    url: str = ""
    password: str = "hush"
    asked: list[tuple[str, str, dict[str, str]]] = field(default_factory=list)
    refusal: tuple[int, dict[str, str]] | None = None
    """An answer in the place of every other one."""
    more: str = ""
    """What it lists besides its files."""

    def methods(self) -> list[str]:
        return [method for method, _, _ in self.asked]


def entry(cloud: Cloud, place: Path) -> str:
    name = quote(f"{PREFIX}/{place.relative_to(cloud.root).as_posix()}".removesuffix("/."))
    if place.is_dir():
        known, unknown = "<d:resourcetype><d:collection/></d:resourcetype>", "<d:getcontentlength/>"
        name += "/"
    else:
        tag = hashlib.md5(place.read_bytes()).hexdigest()
        known = f'<d:resourcetype/><d:getetag>"{tag}"</d:getetag>'
        known, unknown = f"{known}<d:getcontentlength>{place.stat().st_size}</d:getcontentlength>", ""
    parts = f"<d:propstat><d:prop>{known}</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat>"
    if unknown:
        parts += f"<d:propstat><d:prop>{unknown}</d:prop><d:status>HTTP/1.1 404 Not Found</d:status></d:propstat>"
    return f"<d:response><d:href>{escape(name)}</d:href>{parts}</d:response>"


@contextmanager
def serving(root: Path) -> Generator[Cloud]:
    cloud = Cloud(root)

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def answer(self, status: int, content: bytes = b"", **headers: str) -> None:
            self.send_response(status)
            for name, value in {"Content-Length": str(len(content)), **headers}.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(content)

        def place(self) -> Path | None:
            """The file that is meant. None when the question is answered already."""
            path = unquote(urlsplit(self.path).path)
            headers = {name.lower(): value for name, value in self.headers.items()}
            self.body = self.rfile.read(int(headers.get("content-length", 0)))
            cloud.asked.append((self.command, path, headers))
            expected = f"Basic {b64encode(f'etl:{cloud.password}'.encode()).decode()}"
            if cloud.refusal:
                self.answer(cloud.refusal[0], b"", **cloud.refusal[1])
            elif headers.get("authorization") != expected:
                self.answer(401, headers.get("authorization", "").encode())
            elif not path.startswith(PREFIX):
                self.answer(405)
            else:
                return cloud.root / path.removeprefix(PREFIX).strip("/")
            return None

        def do_PROPFIND(self) -> None:
            place = self.place()
            if place is None:
                return None
            if not place.exists():
                return self.answer(404)
            inside = sorted(place.iterdir()) if self.headers["Depth"] == "1" and place.is_dir() else []
            text = "".join(entry(cloud, item) for item in [place, *inside]) + cloud.more
            content = f'<?xml version="1.0"?><d:multistatus xmlns:d="DAV:">{text}</d:multistatus>'.encode()
            return self.answer(207, content)

        def do_GET(self) -> None:
            if place := self.place():
                self.answer(200, place.read_bytes()) if place.is_file() else self.answer(404)

        def do_PUT(self) -> None:
            if place := self.place():
                if place.suffix == ".part" or "content-length" not in cloud.asked[-1][2]:
                    # As Nextcloud and some of the proxies in front of it do.
                    return self.answer(403)
                if not place.parent.exists():
                    return self.answer(409)
                place.write_bytes(self.body)
                self.answer(201)
            return None

        def do_MKCOL(self) -> None:
            if place := self.place():
                if place.exists():
                    return self.answer(405)
                place.mkdir()
                self.answer(201)
            return None

        def log_message(self, *_: Any) -> None: ...

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    # `shutdown` waits until the loop looks again, which it does only twice a second by default.
    Thread(target=server.serve_forever, args=[0.01], daemon=True).start()
    cloud.url = f"http://127.0.0.1:{server.server_port}{quote(PREFIX)}"
    yield cloud
    server.shutdown()
    server.server_close()
