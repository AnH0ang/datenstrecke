"""The way from the jail of a project to MLflow. MLflow has no sign-in here, and calls its workspaces no hard boundary.
So a project never reaches it. It speaks to this gateway, which sends everything on to the workspace of that project."""

import threading
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler
from itertools import pairwise
from pathlib import Path
from socketserver import ThreadingMixIn, UnixStreamServer
from urllib.parse import unquote, urlsplit

import httpx
import structlog
from django.conf import settings

from datenstrecke.integrations.sandbox import sandbox_active

logger = structlog.get_logger(__name__)

WORKSPACE = "X-MLFLOW-WORKSPACE"
PART = 1024 * 1024
HOP = {"connection", "host", "keep-alive", "proxy-connection", "te", "trailer", "transfer-encoding", "upgrade"}
"""Headers that are about one connection, and not about the request."""


class Server(ThreadingMixIn, UnixStreamServer):
    daemon_threads = True

    def __init__(self, socket: Path, *, workspace: str) -> None:
        self.workspace, self.ready = workspace, False
        self.client = httpx.Client(timeout=httpx.Timeout(10, read=600, write=600))
        super().__init__(str(socket), Handler)

    def workspace_ensure(self) -> None:
        """Make the workspace of the project before its first request, because a project may make none itself."""
        if not self.ready:
            address = f"{settings.MLFLOW_TRACKING_URI.rstrip('/')}/api/3.0/mlflow/workspaces"
            # The answer to one that exists already is an error, and just as good.
            self.client.post(address, json={"name": self.workspace})
            self.ready = True


class Handler(BaseHTTPRequestHandler):
    server: Server  # type: ignore[assignment]
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: object) -> None:
        return

    def allowed(self) -> bool:
        """Only the API, without the part that names other workspaces."""
        path = unquote(urlsplit(self.path).path)
        parts = path.removeprefix(urlsplit(settings.MLFLOW_TRACKING_URI).path.rstrip("/")).strip("/").split("/")
        # The files of a workspace are in a folder with its name.
        named = [after for part, after in pairwise([*parts, ""]) if part == "workspaces"]
        files = "mlflow-artifacts" in parts
        return (
            parts[0] == "api" and ".." not in parts and all(files and name == self.server.workspace for name in named)
        )

    def body(self) -> Iterator[bytes]:
        if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
            while size := int(self.rfile.readline().split(b";")[0], 16):
                yield self.rfile.read(size)
                self.rfile.readline()
            self.rfile.readline()
            return
        left = int(self.headers.get("Content-Length") or 0)
        while left and (part := self.rfile.read(min(left, PART))):
            left -= len(part)
            yield part

    def forward(self) -> None:
        if not self.allowed():
            self.close_connection = True
            self.send_error(403, "This address of MLflow is closed to projects")
            return
        # What the project says about its workspace is dropped, in upper and in lower case.
        dropped = {*HOP, WORKSPACE.lower()}
        headers = {name: value for name, value in self.headers.items() if name.lower() not in dropped}
        headers[WORKSPACE] = self.server.workspace
        parts = urlsplit(settings.MLFLOW_TRACKING_URI)
        empty = "Content-Length" not in self.headers and "Transfer-Encoding" not in self.headers
        try:
            self.server.workspace_ensure()
            content = None if empty else self.body()
            with self.server.client.stream(
                self.command, f"{parts.scheme}://{parts.netloc}{self.path}", headers=headers, content=content
            ) as answer:
                self.answer(answer)
        except httpx.HTTPError as error:
            logger.warning("mlflow did not answer a project", workspace=self.server.workspace, error=str(error))
            self.close_connection = True
            self.send_error(502, "MLflow cannot be reached")

    def answer(self, answer: httpx.Response) -> None:
        self.send_response(answer.status_code)
        for name, value in answer.headers.multi_items():
            if name.lower() not in HOP:
                self.send_header(name, value)
        chunked = "content-length" not in answer.headers and self.command != "HEAD"
        if chunked:
            self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        if self.command == "HEAD":
            return
        for part in answer.iter_raw(PART):
            self.wfile.write(b"%x\r\n%s\r\n" % (len(part), part) if chunked else part)
        if chunked:
            self.wfile.write(b"0\r\n\r\n")

    do_DELETE = do_GET = do_HEAD = do_PATCH = do_POST = do_PUT = forward


@contextmanager
def gateway_open(home: Path, *, workspace: str) -> Generator[str]:
    """The address under which a process finds MLflow. In a jail, that is a socket in its home."""
    if not sandbox_active():
        yield settings.MLFLOW_TRACKING_URI
        return
    socket = home / "mlflow.sock"
    with Server(socket, workspace=workspace) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield f"unix:{socket}:{urlsplit(settings.MLFLOW_TRACKING_URI).path}"
        finally:
            server.shutdown()
            server.client.close()
