"""A small web service for tests, on a free port of this machine."""

import json
from collections.abc import Callable, Generator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from typing import Any
from urllib.parse import parse_qs, urlsplit


class Service:
    """Answers with what a test puts in, and remembers what it was asked."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, str, dict[str, Any], dict[str, str]]] = []
        self.bodies: list[bytes] = []
        """What came with each question."""
        self.answer: Callable[[str, dict[str, Any], dict[str, str]], Any] = lambda path, params, headers: []
        self.url = ""

    def params(self) -> list[dict[str, Any]]:
        return [params for _, _, params, _ in self.asked]

    def sent(self) -> list[Any]:
        return [json.loads(body) for body in self.bodies]


@contextmanager
def serving() -> Generator[Service]:
    """An answer is a body, or a status with a body and headers. Text is sent as it is, and the rest as JSON."""
    found = Service()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parts = urlsplit(self.path)
            params = {name: values[0] if len(values) == 1 else values for name, values in parse_qs(parts.query).items()}
            headers = {name.lower(): value for name, value in self.headers.items()}
            found.bodies.append(self.rfile.read(int(headers.get("content-length", 0))))
            found.asked.append((self.command, parts.path, params, headers))
            answer = found.answer(parts.path, params, headers)
            status, body, more = answer if isinstance(answer, tuple) else (200, answer, {})
            content = body if isinstance(body, bytes) else body.encode() if isinstance(body, str) else json.dumps(body)
            content = content.encode() if isinstance(content, str) else content
            self.send_response(status)
            for name, value in {"Content-Length": str(len(content)), **more}.items():
                self.send_header(name, value)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(content)

        do_HEAD = do_POST = do_PUT = do_GET

        def log_message(self, *_: Any) -> None: ...

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    # `shutdown` waits until the loop looks again, which it does only twice a second by default.
    Thread(target=server.serve_forever, args=[0.01], daemon=True).start()
    found.url = f"http://127.0.0.1:{server.server_port}/v1"
    yield found
    server.shutdown()
    server.server_close()
