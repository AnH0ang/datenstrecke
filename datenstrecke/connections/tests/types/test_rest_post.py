"""Requests with a body, and that one which can change something is sent only once."""

import socket
import time
from collections.abc import Generator
from datetime import date
from types import SimpleNamespace
from typing import Any
from urllib.parse import parse_qs

import polars as pl
import pytest
from pydantic import ValidationError

from datenstrecke.connections.tests.types.web_service import Service, serving
from datenstrecke.connections.types import Place, web
from datenstrecke.connections.types.request import Request
from datenstrecke.connections.types.rest import Rest
from datenstrecke.core.exceptions import DefinitionError, StepError
from datenstrecke.core.expressions import Context
from datenstrecke.explorations.types import BaseExploration
from datenstrecke.projects.tests.folders import Folder
from datenstrecke.runs.executor import step_run
from datenstrecke.runs.workspace import Workspace

ROWS = [{"id": index, "name": f"n{index}"} for index in range(1, 8)]


@pytest.fixture
def service() -> Generator[Service]:
    with serving() as found:
        yield found


@pytest.fixture
def waits(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """The seconds that would have been waited."""
    found: list[float] = []
    monkeypatch.setattr(web, "time", SimpleNamespace(sleep=found.append, monotonic=time.monotonic))
    return found


def place(**values: Any) -> Place:
    return Place(connection="api", request=Request.model_validate({"method": "POST", **values}))


def read(service: Service, **values: Any) -> pl.DataFrame:
    return Rest(url=service.url, timeout=1, allow_post=True).scan(place(**values)).collect()


# ------------------------------------------------------------------ the body


def test_variables_reach_a_json_body(service):
    service.answer = lambda path, params, headers: ROWS
    context = Context(run_date=date(2026, 12, 28), params={"city": "Köln", "most": 5})
    body = {
        "filter": {"since": "${run.date}", "city": "in ${params.city}"},
        "limit": "${params.most}",
        "tags": ["a", None],
    }
    asked = place(path="search", params={"v": 2}, body=body).filled(context)
    assert Rest(url=service.url, allow_post=True).scan(asked).collect().height == 7
    [(method, path, params, headers)] = service.asked
    assert (method, path, params, headers["content-type"]) == ("POST", "/v1/search", {"v": "2"}, "application/json")
    assert service.sent() == [{"filter": {"since": "2026-12-28", "city": "in Köln"}, "limit": 5, "tags": ["a", None]}]


def test_a_form_is_sent_as_a_web_page_does_it(service):
    service.answer = lambda path, params, headers: ROWS
    read(service, encoding="form", body={"q": "a b&c", "tag": ["x", "y"], "open": True, "none": None})
    assert service.asked[0][3]["content-type"] == "application/x-www-form-urlencoded"
    assert parse_qs(service.bodies[0].decode()) == {"q": ["a b&c"], "tag": ["x", "y"], "open": ["true"]}


@pytest.mark.parametrize(
    ("pages", "marks"),
    [
        ({"type": "number", "param": "page.number"}, [{"size": 3, "number": number} for number in (1, 2, 3, 4)]),
        ({"type": "offset", "param": "page.offset"}, [{"size": 3, "offset": offset} for offset in (0, 3, 6, 7)]),
        (
            {"type": "cursor", "cursor": "next", "param": "page.after"},
            [{"size": 3}, *({"size": 3, "after": mark} for mark in "36")],
        ),
    ],
)
def test_the_page_can_stand_in_the_body(service, pages, marks):
    def answer(path, params, headers):
        page = service.sent()[-1]["page"]
        start = page.get("offset", int(page.get("after", 0)) or 3 * (page.get("number", 1) - 1))
        return {"items": ROWS[start:][:3], "next": str(start + 3) if start + 3 < 7 else None}

    service.answer = answer
    found = read(service, rows="items", body={"page": {"size": 3}}, pages={**pages, "sent_in": "body"})
    assert found.to_dicts() == ROWS
    assert [body["page"] for body in service.sent()] == marks
    assert service.params() == [{}] * len(marks)


def test_the_page_stands_in_the_address_of_a_post_unless_told_otherwise(service):
    service.answer = lambda path, params, headers: ROWS[3 * (int(params["page"]) - 1) :][:3]
    assert read(service, body={"q": 1}, pages={"type": "number"}).height == 7
    assert service.sent() == [{"q": 1}] * 4


@pytest.mark.parametrize(
    ("given", "message"),
    [
        ({"method": "GET", "body": {"a": 1}}, "body needs method: POST"),
        ({"method": "GET", "read_only": True}, "read_only needs method: POST"),
        ({"method": "GET", "pages": {"type": "number", "sent_in": "body"}}, "Only a POST has a body"),
        ({"encoding": "form", "body": {"a": {"b": 1}}}, "nested needs encoding: json"),
    ],
)
def test_what_does_not_go_together_is_refused(given, message):
    with pytest.raises(ValidationError, match=message):
        place(**given)


def test_a_redirect_does_not_turn_it_into_another_question(service):
    """A 301 makes a GET of it, which some services answer with a list of everything."""
    service.answer = lambda path, params, headers: (
        (301, "", {"Location": f"{service.url}/new"}) if path == "/v1/old" else ROWS
    )
    with pytest.raises(DefinitionError, match=r"leads to http.*/v1/new, where a POST does not go"):
        read(service, path="old")
    service.answer = lambda path, params, headers: (
        (307, "", {"Location": f"{service.url}/new"}) if path == "/v1/old" else ROWS
    )
    assert read(service, path="old", body={"q": 1}).height == 7
    assert [method for method, *_ in service.asked][-2:] == ["POST", "POST"]
    assert service.bodies[-2:] == [b'{"q": 1}'] * 2


# ------------------------------------------------------------------ only once


def slow(*_: Any) -> list[Any]:
    time.sleep(1.2)
    return []


@pytest.mark.parametrize("answer", [lambda *_: (503, "", {}), lambda *_: (429, "", {"Retry-After": "1"}), slow])
def test_what_the_service_may_have_received_is_not_sent_again(service, waits, answer):
    service.answer = answer
    with pytest.raises(StepError, match="sent only once, because a POST can change something"):
        read(service, body={"order": 1})
    assert (len(service.asked), waits) == (1, [])


def test_what_only_reads_is_sent_again(service, waits):
    answers = iter([(503, "", {}), (429, "", {"Retry-After": "7"}), ROWS])
    service.answer = lambda path, params, headers: next(answers)
    assert read(service, read_only=True).height == 7
    assert waits == [2, 7]
    service.answer = lambda path, params, headers: (503, "", {})
    with pytest.raises(ConnectionError, match="answered 503"):
        read(service, read_only=True)


def test_it_is_tried_again_as_long_as_nobody_opens(waits):
    with socket.create_server(("127.0.0.1", 0)) as taken:
        port = taken.getsockname()[1]
    with pytest.raises(ConnectionError, match="refused"):
        Rest(url=f"http://127.0.0.1:{port}", allow_post=True).scan(place())
    assert waits == [2, 4, 8, 16]


def test_nothing_is_sent_again_after_a_redirect(service, waits):
    """The service has done its work when it leads on to the result, also when nobody is there."""
    with socket.create_server(("127.0.0.1", 0)) as taken:
        port = taken.getsockname()[1]
    service.answer = lambda path, params, headers: (303, "", {"Location": f"http://127.0.0.1:{port}/"})
    with pytest.raises(StepError, match="sent only once"):
        read(service)
    assert (len(service.asked), waits) == (1, [])


FLOW = """
datasets:
  orders:
    connection: api
    request:
      method: POST
      path: orders
      body: {day: "${run.date}"}
transforms:
  count:
    type: query
    inputs: {data: orders}
    outputs: {data: totals}
    ops:
      - select: [id]
"""


def test_only_a_build_sends_what_can_change_something(service, folder: Folder):
    """Somebody who edits the flow or looks at it does not, and neither does a second attempt of the step."""
    service.answer = lambda path, params, headers: ROWS
    folder.write("connections.yaml", f"api: {{type: rest, url: '{service.url}', allow_post: true}}\n")
    folder.write("flows/main.yaml", FLOW)
    assert folder.check().diagnostics == []
    assert "orders" not in folder.check().schemas
    preview = folder.workspace().under(folder.plan().fingerprints(), 100, preview=True)
    with pytest.raises(StepError, match="which only a build does"):
        preview.frame("totals")
    assert service.asked == []
    assert folder.plan().step("orders").retries == 0
    assert folder.build() == {"orders": "built", "count": "built"}
    assert service.sent() == [{"day": "2026-12-26"}]
    # The columns are the ones of the last build, also when the request has changed since then.
    folder.replace("flows/main.yaml", "path: orders", "path: other")
    checked = folder.check()
    assert (checked.schemas["totals"], checked.remembered) == ({"id": "Int64"}, ["orders"])
    # The flow says that it only reads. That lets a build try again, and nobody else ask.
    folder.replace("flows/main.yaml", "path: other", "path: other\n      read_only: true")
    assert folder.check().remembered == ["orders"]
    preview = folder.workspace().under(folder.plan().fingerprints(), 100, preview=True)
    with pytest.raises(StepError, match="which only a build does"):
        preview.frame("totals")
    assert len(service.asked) == 1
    assert folder.plan().step("orders").retries == 2


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_without_a_connection_the_last_answer_still_tells_the_columns(service, folder: Folder, method):
    """As on a branch without a binding of its own."""
    service.answer = lambda path, params, headers: ROWS
    flow = FLOW if method == "POST" else FLOW.replace("POST", "GET").replace('      body: {day: "${run.date}"}\n', "")
    folder.write("connections.yaml", f"api: {{type: rest, url: '{service.url}', allow_post: true}}\n")
    folder.write("flows/main.yaml", flow)
    folder.build()
    folder.write("connections.yaml", "")
    assert folder.check().schemas["totals"] == {"id": "Int64"}
    assert folder.check().diagnostics == []
    folder.replace("flows/main.yaml", "path: orders", "path: other")
    assert [item.code for item in folder.check().diagnostics] == ["no_binding"]


def test_only_a_connection_that_allows_it_sends_one(service, folder: Folder):
    """The flow cannot decide it, because whoever writes a flow need not answer for the connection."""
    folder.write("connections.yaml", f"api: {{type: rest, url: '{service.url}'}}\n")
    folder.write("flows/main.yaml", FLOW.replace("path: orders", "path: orders\n      read_only: true"))
    [found] = folder.check().diagnostics
    assert (found.node, found.field, found.code) == ("orders", "request.method", "post_refused")
    assert "Somebody who may change the connection can allow it" in found.message
    plan = folder.plan(["orders"])
    result = step_run(folder.workspace().under(plan.fingerprints()), plan.step("orders"))
    assert (result.status, result.retryable) == ("failed", False)
    assert "This connection sends no POST" in result.error
    assert service.asked == []


def test_a_failure_is_not_worth_another_attempt_of_the_step(service, folder: Folder, waits):
    service.answer = lambda path, params, headers: (503, "", {})
    folder.write("connections.yaml", f"api: {{type: rest, url: '{service.url}', allow_post: true}}\n")
    folder.write("flows/main.yaml", FLOW)
    plan = folder.plan(["orders"])
    workspace: Workspace = folder.workspace().under(plan.fingerprints())
    result = step_run(workspace, plan.step("orders"))
    assert (result.status, result.retryable, len(service.asked)) == ("failed", False, 1)


@pytest.mark.parametrize("more", ["", "\n      read_only: true"])
def test_it_keeps_a_snapshot(folder: Folder, more):
    flow = FLOW.replace("    connection: api", "    connection: api\n    stored: false")
    folder.write("flows/main.yaml", flow.replace("path: orders", f"path: orders{more}"))
    assert any("A POST needs a snapshot" in item.message for item in folder.project().diagnostics)


def test_a_trial_sends_it_once(service, folder: Folder):
    """Somebody has clicked for it."""
    service.answer = lambda path, params, headers: {"items": ROWS, "next": 2}
    folder.write("connections.yaml", f"api: {{type: rest, url: '{service.url}', allow_post: true}}\n")
    pages = {"type": "cursor", "cursor": "next", "param": "after", "sent_in": "body"}
    request = {"method": "POST", "body": {"day": "${run.date}"}, "rows": "items", "pages": pages}
    asked = BaseExploration.parse({"type": "request", "connection": "api", "request": request})
    found = asked.explore(folder.workspace()).values()
    assert (found["rows"], found["next"], found["error"]) == (7, "after=2", "")
    assert service.sent() == [{"day": "2026-12-26"}]
