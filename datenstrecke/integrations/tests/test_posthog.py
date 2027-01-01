"""What reaches PostHog, as a server of this test gets it. Nothing is sent anywhere else."""

import gzip
import json
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from typing import Any

import pytest
from django.urls import reverse

from datenstrecke.access.models import AuditEntry
from datenstrecke.integrations import posthog
from datenstrecke.runs.services.runs import run_create, run_finish
from datenstrecke.users.models import User
from datenstrecke.users.services import user_usage_answer

SECRET = "nina@example.com owes 42"


@pytest.fixture
def sent(settings: Any) -> Iterator[Callable[[], list[dict[str, Any]]]]:
    """The events so far. Asking for them sends what is still waiting."""
    events: list[dict[str, Any]] = []

    class Ingestion(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers["Content-Length"]))
            if self.headers.get("Content-Encoding") == "gzip":
                body = gzip.decompress(body)
            events.extend(json.loads(body)["batch"])
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"status": 1}')

        def log_message(self, *_: Any) -> None:
            pass

    with HTTPServer(("127.0.0.1", 0), Ingestion) as server:
        # `shutdown` waits until the loop looks again, which it does only twice a second by default.
        Thread(target=server.serve_forever, args=[0.01], daemon=True).start()
        settings.POSTHOG_TOKEN, settings.POSTHOG_HOST = "phc_test", f"http://127.0.0.1:{server.server_port}"
        posthog.client.cache_clear()

        def flushed() -> list[dict[str, Any]]:
            posthog.client().flush()
            return events

        yield flushed
        posthog.client().shutdown()
        posthog.client.cache_clear()
        server.shutdown()


@pytest.fixture
def owner(owner: User) -> User:
    """An account as `user_create` makes it. The usual one of the tests has nothing in the place of its password."""
    owner.set_unusable_password()
    owner.save()
    return owner


def answer(client: Any, allowed: bool) -> Any:
    return client.post(reverse("api:authentication:usage-answer"), {"allowed": allowed}, format="json")


def branch_make(client: Any, name: str) -> Any:
    address = reverse("api:projects:branch-create", args=["shop"])
    return client.post(address, {"name": name}, format="json")


def test_only_who_agrees_is_followed(sent, shop, owner, client_of):
    client = client_of(owner)
    assert branch_make(client, "before-an-answer").status_code == 200
    answer(client, False)
    assert branch_make(client, "after-a-no").status_code == 200
    assert sent() == []

    answer(client, True)
    assert branch_make(client, "nina-tries").status_code == 200
    answer(client, False)
    assert branch_make(client, "after-another-no").status_code == 200
    events = sent()
    assert [event["event"] for event in events] == ["usage_answer", "branch_create"]
    assert {event["distinct_id"] for event in events} == {str(owner.id)}
    assert events[1]["properties"]["outcome"] == "allowed"
    assert events[1]["properties"]["via"] == "studio"


def test_an_event_names_nothing_of_a_project(sent, shop, owner, client_of):
    user_usage_answer(user=owner, allowed=True)
    branch_make(client_of(owner), "nina-tries")
    text = json.dumps(sent())
    assert "branch_create" in text
    assert not [name for name in ("shop", "nina-tries", owner.email) if name in text]


def test_without_a_project_at_posthog_nothing_is_sent(sent, settings, shop, owner, client_of):
    user_usage_answer(user=owner, allowed=True)
    settings.POSTHOG_TOKEN = ""
    branch_make(client_of(owner), "work-2")
    assert sent() == []


def test_an_error_comes_without_its_text(sent, shop, owner, client_of, monkeypatch):
    def broken(**_: Any) -> None:
        try:
            raise ValueError(SECRET)
        except ValueError as error:
            raise RuntimeError(f"no branch for {SECRET}") from error

    monkeypatch.setattr("datenstrecke.projects.apis.branches.branch_create", broken)
    user_usage_answer(user=owner, allowed=True)
    client = client_of(owner)
    client.raise_request_exception = False
    assert branch_make(client, "work-2").status_code == 500
    (error,) = [event["properties"] for event in sent() if event["event"] == "$exception"]
    assert error["operation"] == "branch_create"
    assert [(found["type"], found["value"]) for found in error["$exception_list"]] == [
        ("RuntimeError", "RuntimeError"),
        ("ValueError", "ValueError"),
    ]
    assert error["$exception_list"][0]["stacktrace"]["frames"]
    assert SECRET not in json.dumps(sent())


def test_a_refused_request_is_no_error(sent, shop, owner, client_of):
    user_usage_answer(user=owner, allowed=True)
    assert branch_make(client_of(owner), "no such/../name").status_code == 400
    assert [(event["event"], event["properties"]["outcome"]) for event in sent()] == [("branch_create", "failed")]


def test_the_end_of_a_run_is_an_event(sent, inline, shop, owner):
    user_usage_answer(user=owner, allowed=True)
    run = run_create(project=shop, environment="work", actor=owner)
    inline(str(run.id))
    assert run_finish(run_id=str(run.id), cancelled=False) == "succeeded"
    (event,) = [event["properties"] for event in sent() if event["event"] == "run_finish"]
    assert (event["status"], event["environment"], event["models_trained"]) == ("succeeded", "dev", 0)
    assert event["steps"] > 0


def test_the_session_says_where_usage_data_goes(sent, settings, owner, client_of):
    client, address = client_of(owner), reverse("api:authentication:session-get")
    found = client.get(address).json()
    assert found["posthog"] == {"token": "phc_test", "host": settings.POSTHOG_HOST}
    assert found["user"]["usage_allowed"] is None
    answer(client, True)
    assert client.get(address).json()["user"]["usage_allowed"] is True
    assert list(AuditEntry.objects.filter(operation="usage_answer").values_list("target", flat=True)) == ["allowed"]
    owner.refresh_from_db()
    assert owner.usage_answered_at

    settings.POSTHOG_TOKEN = ""
    assert client.get(address).json()["posthog"] is None
