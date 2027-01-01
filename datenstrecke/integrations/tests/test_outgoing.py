import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from ipaddress import ip_address

import httpx
import pygit2
import pytest

from datenstrecke.connections.models import Channel
from datenstrecke.connections.services.channels import channel_send, channel_set
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations import outgoing
from datenstrecke.integrations.outgoing import address_check, proxy_get, proxy_start
from datenstrecke.projects.services.projects import project_update


class Inside(BaseHTTPRequestHandler):
    """A server that nobody outside should reach, and one that sends people to it."""

    asked: list[tuple[str, str]]

    def log_message(self, *args):
        pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        self.asked.append((self.path, self.rfile.read(length).decode()))
        away = self.path.startswith("/away")
        self.send_response(307 if away else 200)
        if away:
            self.send_header("Location", f"http://closed.test:{self.server.server_port}/secret")
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")

    do_GET = do_POST


@pytest.fixture
def inside():
    Inside.asked = []
    server = HTTPServer(("127.0.0.1", 0), Inside)
    # `shutdown` waits until the loop looks again, which it does only twice a second by default.
    threading.Thread(target=server.serve_forever, args=[0.01], daemon=True).start()
    yield server.server_port
    server.shutdown()


@pytest.fixture
def names(monkeypatch):
    """Names that lead to this machine. `closed.test` is the one that no project may reach."""
    here = [ip_address("127.0.0.1")]
    monkeypatch.setattr(outgoing, "addresses_of", lambda host: here if host.endswith(".test") else [])
    known = {"closed": False}

    def allowed(address):
        return not known["closed"]

    monkeypatch.setattr(outgoing, "address_allowed", allowed)
    return known


def test_a_call_arrives_as_it_was_sent(inside, names):
    answer = httpx.post(f"http://open.test:{inside}/hook?a=1&b=2", json={"text": "Grüße"}, proxy=proxy_get())
    assert (answer.status_code, answer.text) == (200, "ok")
    assert Inside.asked == [("/hook?a=1&b=2", '{"text":"Grüße"}')]


def test_a_closed_address_is_not_even_called(inside, names):
    names["closed"] = True
    assert httpx.get(f"http://closed.test:{inside}/secret", proxy=proxy_get()).status_code == 403
    with pytest.raises(httpx.ProxyError, match="Closed to projects"):
        httpx.get(f"https://closed.test:{inside}/secret", proxy=proxy_get())
    assert Inside.asked == []


def test_a_redirect_is_looked_at_as_well(inside, monkeypatch):
    monkeypatch.setattr(outgoing, "addresses_of", lambda host: [ip_address("127.0.0.1")])
    looks = iter([True, False])
    monkeypatch.setattr(outgoing, "address_allowed", lambda address: next(looks))
    answer = httpx.get(f"http://open.test:{inside}/away", follow_redirects=True, proxy=proxy_get())
    assert answer.status_code == 403
    assert [path for path, _ in Inside.asked] == ["/away"]


def test_a_name_that_changes_its_mind_leads_nowhere(inside, names, monkeypatch):
    """The first look finds an open address. What counts is the one that the connection is made to."""
    address_check(f"http://rebind.test:{inside}/")
    names["closed"] = True
    assert httpx.get(f"http://rebind.test:{inside}/", proxy=proxy_get()).status_code == 403
    assert Inside.asked == []


def test_git_goes_the_same_way(inside, names, tmp_path):
    names["closed"] = True
    with pytest.raises(pygit2.GitError):
        pygit2.clone_repository(f"http://closed.test:{inside}/x.git", tmp_path / "x", bare=True, proxy=proxy_start())
    assert Inside.asked == []


def test_nobody_saves_an_address_that_is_closed(shop, settings):
    settings.REACHABLE_NETWORKS = []
    with pytest.raises(ApplicationError) as error:
        channel_set(project=shop, name="ops", kind="webhook", target="", url="http://169.254.169.254/latest")
    assert error.value.code == "address_closed"
    with pytest.raises(ApplicationError) as error:
        project_update(project=shop, data={"remote_url": "https://localhost/x.git"})
    assert error.value.code == "address_closed"


def test_a_channel_from_before_says_why_it_fails(shop, settings):
    settings.REACHABLE_NETWORKS = []
    channel = Channel.objects.create(
        project=shop, name="ops", kind="webhook", target="localhost", secrets={"url": "http://127.0.0.1:9/hook"}
    )
    assert not channel_send(channel=channel, title="Hello", text="", event={})
    channel.refresh_from_db()
    assert "closed to projects" in channel.send_error


def test_the_proxy_of_the_operator_goes_first(monkeypatch):
    monkeypatch.setenv("https_proxy", "http://proxy.test:3128")
    assert proxy_get() is None
