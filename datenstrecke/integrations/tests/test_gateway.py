import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

import httpx
import pytest

from datenstrecke.core.relay import socket_file_open
from datenstrecke.integrations import gateway


class Mlflow(BaseHTTPRequestHandler):
    """Writes down what it is asked, and sends the body back."""

    protocol_version = "HTTP/1.1"
    asked: list[tuple[str, str, str | None]]

    def log_message(self, *args):
        pass

    def do_GET(self):
        body = b"".join(gateway.Handler.body(self)) or b"hello"
        self.asked.append((self.command, self.path, self.headers.get("X-MLFLOW-WORKSPACE")))
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_POST = do_PUT = do_GET


@pytest.fixture
def mlflow(settings, monkeypatch):
    Mlflow.asked = []
    server = HTTPServer(("127.0.0.1", 0), Mlflow)
    # `shutdown` waits until the loop looks again, which it does only twice a second by default.
    threading.Thread(target=server.serve_forever, args=[0.01], daemon=True).start()
    settings.MLFLOW_TRACKING_URI = f"http://127.0.0.1:{server.server_port}/mlflow"
    monkeypatch.setattr(gateway, "sandbox_active", lambda: True)
    yield Mlflow
    server.shutdown()


@pytest.fixture
def address(mlflow):
    """What the client of MLflow gets, through the socket file of a jail."""
    # The path of a socket may have about a hundred letters, and `tmp_path` has more.
    with TemporaryDirectory() as home, gateway.gateway_open(Path(home), workspace="ours") as found:
        yield socket_file_open(found)


def test_every_request_goes_to_the_workspace_of_the_project(address, mlflow):
    data = b"x" * 3_000_000
    asked = Request(f"{address}/api/2.0/mlflow/runs/create?a=1", data=data, headers={"X-MLFLOW-WORKSPACE": "theirs"})
    assert urlopen(asked).read() == data
    assert mlflow.asked == [
        ("POST", "/mlflow/api/3.0/mlflow/workspaces", None),
        ("POST", "/mlflow/api/2.0/mlflow/runs/create?a=1", "ours"),
    ]


def test_a_body_without_a_length_arrives(address):
    parts = iter([b"one", b"two"])
    assert httpx.put(f"{address}/api/2.0/mlflow-artifacts/artifacts/1/model", content=parts).content == b"onetwo"


@pytest.mark.parametrize(
    ("path", "status"),
    [
        ("/api/2.0/mlflow-artifacts/artifacts/workspaces/ours/1/model", 200),
        ("/api/2.0/mlflow-artifacts/artifacts/workspaces/theirs/1/model", 403),
        ("/api/2.0/mlflow-artifacts/artifacts/x/../workspaces/theirs/1", 403),
        ("/api/2.0/mlflow-artifacts/artifacts/%2e%2e/workspaces/theirs/1", 403),
        ("/api/3.0/mlflow/workspaces", 403),
        ("/api/3.0/mlflow/workspaces/ours", 403),
        ("/graphql", 403),
        ("/", 403),
    ],
)
def test_the_rest_of_mlflow_is_closed(address, mlflow, path, status):
    host = httpx.URL(address)
    with httpx.Client() as client:
        request = client.build_request("GET", host.copy_with(raw_path=f"{host.path}{path}".encode()))
        assert client.send(request).status_code == status
    assert all(workspace in (None, "ours") for *_, workspace in mlflow.asked)


def test_mlflow_that_is_away_is_an_error_and_no_hang(address, settings):
    settings.MLFLOW_TRACKING_URI = "http://127.0.0.1:9/mlflow"
    assert httpx.get(f"{address}/api/2.0/mlflow/runs/get").status_code == 502
