"""Web services, against a small server inside the test."""

import io
import logging
import time
from collections.abc import Callable, Generator
from datetime import UTC, date, datetime, timedelta
from email.utils import format_datetime
from types import SimpleNamespace
from typing import Any

import polars as pl
import pytest

from datenstrecke.connections.tests.types.test_inside import OUTSIDE
from datenstrecke.connections.tests.types.web_service import Service, serving
from datenstrecke.connections.types import Place, web
from datenstrecke.connections.types.request import Request
from datenstrecke.connections.types.rest import Rest
from datenstrecke.connections.types.tree import branches_find, rows_pick, tree_pick
from datenstrecke.core.exceptions import DefinitionError, StepError
from datenstrecke.core.expressions import Context
from datenstrecke.explorations.types import BaseExploration
from datenstrecke.projects.tests.folders import Folder
from datenstrecke.runs.watching import watch_look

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
    options = {name: values.pop(name) for name in ("format", "options", "refresh") if name in values}
    return Place(connection="api", request=Request.model_validate(values), **options)


def read(service: Service, **values: Any) -> pl.DataFrame:
    return Rest(url=service.url).scan(place(**values)).collect()


# ------------------------------------------------------------------ the sign-in


@pytest.mark.parametrize(
    ("given", "header", "value"),
    [
        ({"sign_in": "header", "key_name": "X-API-Key", "key": "hu/sh"}, "x-api-key", "hu/sh"),
        ({"sign_in": "bearer", "token": "hu/sh"}, "authorization", "Bearer hu/sh"),
        ({"sign_in": "basic", "user": "etl", "password": "hu/sh"}, "authorization", "Basic ZXRsOmh1L3No"),
    ],
)
def test_each_sign_in_is_sent(service, given, header, value):
    service.answer = lambda path, params, headers: ROWS
    connection = Rest(url=service.url, headers={"Accept-Language": "de"}, **given)
    assert connection.scan(place(path="orders")).collect().height == 7
    [(_, path, params, headers)] = service.asked
    assert (path, params, headers[header], headers["accept-language"]) == ("/v1/orders", {}, value, "de")


def test_a_key_in_the_query_is_in_no_error_and_no_log(service, caplog):
    """The service repeats it in a redirect, in the address of the next page and in an error."""
    # A worker logs each request. The settings of the server would hide that here.
    caplog.set_level(logging.INFO, logger="httpx")

    def answer(path, params, headers):
        assert params.get("key") == "hu/sh"
        if path == "/v1/old":
            return 302, "", {"Location": f"{service.url}/orders?key=hu%2Fsh&page=1"}
        if params["page"] == "1":
            return {"items": ROWS, "next": f"{service.url}/orders?page=2&key=hu%2Fsh"}
        return 400, "Unknown page for hu/sh or hu%2Fsh", {}

    service.answer = answer
    connection = Rest(url=service.url, sign_in="query", key_name="key", key="hu/sh")
    asked = place(path="old", rows="items", pages={"type": "cursor", "cursor": "next"})
    with pytest.raises(DefinitionError, match="Unknown page for ••• or •••") as failed:
        connection.scan(asked)
    text = f"{failed.value} {caplog.text} {connection.identity()}"
    assert "orders?page=2" in caplog.text
    assert "hu/sh" not in text
    assert "hu%2Fsh" not in text


def test_another_host_does_not_get_the_sign_in(service):
    """The same server under another name counts as another host."""
    other = service.url.replace("127.0.0.1", "localhost")
    service.answer = lambda path, params, headers: (
        (302, "", {"Location": f"{other}/moved"}) if path == "/v1/orders" else (401, "Who are you?", {})
    )
    connection = Rest(url=service.url, sign_in="header", key_name="X-API-Key", key="hush")
    with pytest.raises(DefinitionError, match=r"localhost.*signs in only there") as failed:
        connection.scan(place(path="orders"))
    assert failed.value.field == "connection"
    assert ["x-api-key" in headers for *_, headers in service.asked] == [True, False]


@pytest.mark.parametrize(
    ("given", "message"),
    [
        ({"url": "ftp://example.com"}, "starts with https"),
        ({"url": "https://exa mple.com:x"}, "no address"),
        ({"url": "https://etl:hush@example.com"}, "belong in the sign-in"),
        ({"url": "https://example.com?key=hush"}, "belong in the sign-in"),
        ({"url": "https://example.com", "sign_in": "header", "key": "hush"}, "header needs key_name"),
        ({"url": "https://example.com", "sign_in": "bearer"}, "bearer needs token"),
    ],
)
def test_an_incomplete_connection_is_refused(given, message):
    with pytest.raises(ValueError, match=message):
        Rest(**given)


# ------------------------------------------------------------------ the question


def test_variables_reach_the_path_and_the_parameters(service):
    service.answer = lambda path, params, headers: ROWS
    context = Context(run_date=date(2026, 12, 28), params={"city": "Köln", "kinds": "a", "open": True})
    asked = place(
        path="/${params.city}/trips?sort=id&tag=x&tag=y",
        params={"since": "${run.date}", "kind": ["${params.kinds}", "b"], "open": "${params.open}", "none": None},
    )
    Rest(url=service.url).scan(asked.filled(context))
    [(_, path, params, _)] = service.asked
    assert path == "/v1/K%C3%B6ln/trips"
    assert params == {"sort": "id", "tag": ["x", "y"], "since": "2026-12-28", "kind": ["a", "b"], "open": "true"}


@pytest.mark.parametrize("path", ["../admin", "https://example.com/x", *OUTSIDE])
def test_a_path_stays_below_the_address_of_the_connection(service, path):
    with pytest.raises(DefinitionError, match="must come after"):
        read(service, path=path)


# ------------------------------------------------------------------ the answer


def test_rows_are_found_wherever_they_are():
    tree = {"data": {"items": ROWS, "tags": ["a"]}, "meta": {"count": 7}, "@odata.nextLink": "x", "none": None}
    assert rows_pick(tree, "data.items") == ROWS
    assert rows_pick(tree, "data.tags") == [{"value": "a"}]
    assert rows_pick(tree, "meta") == [{"count": 7}]
    assert rows_pick(tree, "none") == []
    assert rows_pick(ROWS, "") == ROWS
    assert tree_pick(tree, "@odata.nextLink") == "x"
    assert tree_pick([tree], "0.data.items.1.id") == 2
    assert [branch.path for branch in branches_find(tree)] == ["data.items", "data.tags"]
    with pytest.raises(DefinitionError, match=r"no items\. The lists in it: data.items, data.tags"):
        rows_pick(tree, "items")
    with pytest.raises(DefinitionError, match="holds no list"):
        rows_pick({"meta": 1}, "meta.items")


def test_the_types_of_a_column_follow_from_all_pages(service):
    """A later page can hold a fraction, a text or a part that the first one lacks."""
    pages = {
        "1": [{"id": 1, "price": 1, "note": None, "at": {"x": 1}}],
        "2": [{"id": 2, "price": 1.5, "note": "new", "at": {"x": 2, "y": 3}, "late": True}],
    }
    service.answer = lambda path, params, headers: pages.get(params["page"], [])
    found = read(service, pages={"type": "number"})
    assert found.to_dicts() == [
        {"id": 1, "price": 1.0, "note": None, "at": {"x": 1, "y": None}, "late": None},
        {"id": 2, "price": 1.5, "note": "new", "at": {"x": 2, "y": 3}, "late": True},
    ]


def test_csv_is_told_by_its_header_and_read_with_options(service):
    pages = {"1": "id;name\n1;a\n", "2": "id;name\n2;b\n"}
    service.answer = lambda path, params, headers: (
        (200, pages.get(params["page"], "id;name\n"), {"Content-Type": "text/csv; charset=utf-8"})
    )
    found = read(service, pages={"type": "number"}, options={"separator": ";"})
    assert found.to_dicts() == [{"id": 1, "name": "a"}, {"id": 2, "name": "b"}]


@pytest.mark.parametrize(
    ("body", "message"),
    [("<html>Sign in, please</html>", "not answer with JSON.*Sign in, please"), ([], "no rows"), ({"a": 1}, "no x")],
)
def test_an_answer_without_rows_is_an_error(service, body, message):
    service.answer = lambda path, params, headers: body
    with pytest.raises((DefinitionError, StepError), match=message):
        read(service, rows="" if body == [] else "x")


@pytest.mark.parametrize("suffix", ["parquet", "xlsx", "csv", "tsv", "ndjson", "json"])
def test_a_file_has_an_address(service, suffix):
    buffer, frame = io.BytesIO(), pl.DataFrame(ROWS)
    writers = {"xlsx": frame.write_excel, "parquet": frame.write_parquet, "csv": frame.write_csv}
    writers["tsv"] = lambda buffer: frame.write_csv(buffer, separator="\t")
    {**writers, "ndjson": frame.write_ndjson, "json": frame.write_json}[suffix](buffer)
    service.answer = lambda path, params, headers: buffer.getvalue()
    assert read(service, path=f"exports/stations.{suffix}").to_dicts() == ROWS
    # The address of the connection can be the one of the file.
    connection = Rest(url=f"{service.url}/stations.{suffix}")
    assert connection.scan(place()).collect().to_dicts() == ROWS


def test_a_folder_of_files_has_no_address(service):
    with pytest.raises(DefinitionError, match="delta is a folder"):
        read(service, format="delta")


# ------------------------------------------------------------------ the next page


def paged(pages: dict[str, Any], param: str, first: str) -> Callable[..., Any]:
    return lambda path, params, headers: pages[params.get(param, first)]


@pytest.mark.parametrize("end", [[], (404, {"detail": "Invalid page"}, {})])
def test_pages_by_number_end_with_an_empty_one_or_none(service, end):
    service.answer = paged({"0": ROWS[:3], "1": ROWS[3:6], "2": ROWS[6:], "3": end}, "p", "")
    found = read(service, params={"size": 3}, pages={"type": "number", "param": "p", "start": 0})
    assert found.to_dicts() == ROWS
    assert [params["p"] for params in service.params()] == ["0", "1", "2", "3"]
    assert {params["size"] for params in service.params()} == {"3"}


def test_an_offset_follows_the_rows_that_came(service):
    """The service sends three rows at most, whatever it is asked for."""
    service.answer = lambda path, params, headers: ROWS[int(params["offset"]) :][:3]
    assert read(service, params={"limit": 100}, pages={"type": "offset"}).to_dicts() == ROWS
    assert [params["offset"] for params in service.params()] == ["0", "3", "6", "7"]


def test_a_cursor_goes_on_after_an_empty_page(service):
    """Some services leave out the list when a page holds nothing, and still have more."""
    pages = {
        "": {"data": {"items": ROWS[:3]}, "next": "b"},
        "b": {"data": {}, "next": "c"},
        "c": {"data": {"items": ROWS[3:]}, "next": ""},
    }
    service.answer = paged(pages, "after", "")
    found = read(service, rows="data.items", pages={"type": "cursor", "cursor": "next", "param": "after"})
    assert found.to_dicts() == ROWS


def test_a_cursor_that_stays_the_same_ends_with_no_rows(service):
    pages = {"": {"items": ROWS, "next": "z"}, "z": {"items": [], "next": "z"}}
    service.answer = paged(pages, "after", "")
    asked = {"rows": "items", "pages": {"type": "cursor", "cursor": "next", "param": "after"}}
    assert read(service, **asked).height == 7
    service.answer = paged({**pages, "": {"items": ROWS, "next": 12.5}}, "x", "")
    with pytest.raises(DefinitionError, match="Name the parameter"):
        read(service, rows="items", pages={"type": "cursor", "cursor": "next"})


@pytest.mark.parametrize("way", ["cursor", "link"])
def test_an_address_leads_to_the_next_page(service, way):
    """Whole, or relative to the page before. Its own parameters are the ones that count."""

    def answer(path, params, headers):
        if "after" in params:
            return {"items": ROWS[3:], "next": None}
        link = {"Link": '</v1/orders?after=3>; rel="next", </v1/orders>; rel="first"'} if way == "link" else {}
        return 200, {"items": ROWS[:3], "next": "?after=3"}, link

    service.answer = answer
    pages = {"type": "cursor", "cursor": "next"} if way == "cursor" else {"type": "link"}
    found = read(service, path="orders", params={"size": 3}, rows="items", pages=pages)
    assert found.to_dicts() == ROWS
    assert service.params() == [{"size": "3"}, {"after": "3"}]


def test_a_loop_without_an_end_is_stopped(service):
    service.answer = lambda path, params, headers: ROWS
    with pytest.raises(DefinitionError, match="Page 2 is the same") as failed:
        read(service, pages={"type": "number", "param": "wrong"})
    assert failed.value.field == "request.pages"
    service.answer = lambda path, params, headers: [{"id": params["page"]}]
    with pytest.raises(DefinitionError, match="more than 4 pages"):
        read(service, pages={"type": "number", "limit": 4})
    assert len(service.asked) == 6


# ------------------------------------------------------------------ patience


def test_it_waits_as_long_as_the_service_says(service, waits):
    soon = format_datetime(datetime.now(UTC) + timedelta(seconds=30), usegmt=True)
    answers = iter([(429, "", {"Retry-After": "7"}), (503, "", {"Retry-After": soon}), (502, "", {}), ROWS])
    service.answer = lambda path, params, headers: next(answers)
    assert read(service).height == 7
    assert waits[0] == 7
    assert waits[1] == pytest.approx(30, abs=5)
    assert waits[2] == 8


def test_it_gives_up_when_that_takes_too_long(service, waits):
    service.answer = lambda path, params, headers: (429, "Come back tomorrow", {"Retry-After": "86400"})
    with pytest.raises(ConnectionError, match=r"answered 429 .*Come back tomorrow"):
        read(service)
    assert (len(service.asked), waits) == (1, [])
    service.answer = lambda path, params, headers: (503, "", {})
    with pytest.raises(ConnectionError, match=r"answered 503 Service Unavailable$"):
        read(service)
    assert (len(service.asked), len(waits)) == (6, 4)


def test_a_refusal_is_final_and_says_why(service, waits):
    service.answer = lambda path, params, headers: (400, {"error": "since is missing"}, {})
    with pytest.raises(DefinitionError, match=r"orders\?x=1 answered 400 Bad Request: .*since is missing"):
        read(service, path="orders", params={"x": 1})
    assert (len(service.asked), waits) == (1, [])


def test_an_answer_that_drips_is_cut_off(service, waits):
    def slow(*_: Any) -> None:
        time.sleep(1.2)
        return ROWS

    service.answer = slow
    started = time.monotonic()
    with pytest.raises(ConnectionError, match=r"(?i)time|complete"):
        Rest(url=service.url, timeout=1).head(place(), 1)
    assert time.monotonic() - started < 5
    assert waits == []


def test_a_secret_with_a_line_break_is_not_shown(service):
    connection = Rest(url=service.url, sign_in="bearer", token="hu\nsh")
    with pytest.raises(ConnectionError, match="not allowed") as failed:
        connection.scan(place())
    assert "hu" not in str(failed.value)


# ------------------------------------------------------------------ in a project


def test_a_file_says_whether_it_changed(service):
    tag = {"ETag": '"one"'}
    service.answer = lambda path, params, headers: (200, "id\n1\n", tag)
    connection = Rest(url=service.url)
    assert connection.state(place(path="x.csv")) == '"one"'
    assert service.asked[0][0] == "HEAD"
    assert connection.state(place(path="x.csv", refresh="1h")) == ""
    assert connection.state(place(path="orders")) == ""
    assert connection.state(place(path="x.csv", pages={"type": "link"})) == ""
    assert len(service.asked) == 1
    service.answer = lambda path, params, headers: (405, "", {})
    assert connection.state(place(path="x.csv")) == ""


def test_the_test_of_a_connection_needs_only_an_open_door(service, waits):
    connection = Rest(url=service.url)
    service.answer = lambda path, params, headers: (404, "", {})
    assert connection.browse() == []
    service.answer = lambda path, params, headers: (401, "", {})
    with pytest.raises(DefinitionError, match="Check the sign-in"):
        connection.browse()
    with pytest.raises(DefinitionError, match="only be read"):
        connection.sink(pl.LazyFrame(), place())


FLOW = """
datasets:
  orders:
    connection: api
    request:
      path: orders
      params: {since: "${run.date}"}
      pages: {type: number}
transforms:
  count:
    type: query
    inputs: {data: orders}
    outputs: {data: totals}
    ops:
      - select: [id]
"""


def test_a_service_is_asked_once_per_build_and_not_for_a_preview(service, folder: Folder):
    """A check asks for one page until there is a snapshot. After that, only a build or another request asks."""
    pages = {"1": ROWS[:4], "2": ROWS[4:]}
    service.answer = lambda path, params, headers: pages.get(params["page"], [])
    folder.write("connections.yaml", f"api: {{type: rest, url: '{service.url}'}}\n")
    folder.write("flows/main.yaml", FLOW)
    assert folder.check().diagnostics == []
    assert len(service.asked) == 1
    assert folder.build() == {"orders": "built", "count": "built"}
    assert [params["page"] for params in service.params()] == ["1", "1", "2", "3"]
    assert service.params()[0]["since"] == "2026-12-26"
    assert folder.check().schemas["totals"] == {"id": "Int64"}
    workspace = folder.workspace().under(folder.plan().fingerprints(), 100, preview=True)
    assert workspace.frame("totals").collect().height == 7
    assert len(service.asked) == 4
    # Another request is another question, and a preview of it reads as few pages as it can.
    folder.replace("flows/main.yaml", "path: orders", "path: other")
    assert folder.check().diagnostics == []
    workspace = folder.workspace().under(folder.plan().fingerprints(), 3, preview=True)
    assert workspace.frame("totals").collect().height == 3
    assert [path for _, path, _, _ in service.asked[4:]] == ["/v1/other"] * 2


def test_a_request_is_not_written_and_not_mixed_with_a_path(service, folder: Folder):
    folder.write("connections.yaml", f"api: {{type: rest, url: '{service.url}'}}\n")
    folder.write("flows/main.yaml", FLOW.replace("outputs: {data: totals}", "outputs: {data: orders}"))
    messages = [item.message for item in folder.project().diagnostics]
    assert any("A request reads from a web service" in message for message in messages)
    folder.write("flows/main.yaml", FLOW.replace("    request:", "    path: x.csv\n    request:"))
    assert any("Give one of path" in item.message for item in folder.project().diagnostics)


def test_a_trigger_watches_only_what_tells_when_it_changes(service, folder: Folder):
    tag = {"ETag": '"one"'}
    service.answer = lambda path, params, headers: (200, "id\n1\n", tag)
    folder.write("connections.yaml", f"api: {{type: rest, url: '{service.url}'}}\n")
    folder.write("flows/main.yaml", "datasets:\n  sales: {connection: api, request: {path: sales.csv}}\n")
    folder.write(
        "datenstrecke.yaml",
        "version: 2\nproject: shop\ntriggers:\n  new: {watch: {datasets: [sales]}, build: [sales]}\n",
    )

    def look() -> str:
        return watch_look(folder.workspace(env="prod"), "new").state

    assert folder.check().diagnostics == []
    first = look()
    tag["ETag"] = '"two"'
    assert first not in ("", look())
    tag.clear()
    with pytest.raises(DefinitionError, match="does not say when sales has changed"):
        look()
    # What is no file would look the same for ever, and the trigger would never start.
    folder.replace("flows/main.yaml", "path: sales.csv", "path: sales")
    [problem] = [item for item in folder.check().diagnostics if item.field == "triggers.new.watch.datasets.0"]
    assert problem.message.startswith("A web service does not tell when sales has changed")
    with pytest.raises(DefinitionError, match="A web service does not tell"):
        look()


# ------------------------------------------------------------------ trying it out


def trial(service: Service, folder: Folder, connection: dict[str, Any] | None = None, **request: Any) -> dict[str, Any]:
    more = "".join(f", {name}: {value}" for name, value in (connection or {}).items())
    folder.write(
        "connections.yaml", f"api: {{type: rest, url: '{service.url}'{more}}}\nfiles: {{type: local, root: .}}\n"
    )
    found = BaseExploration.parse({"type": "request", "connection": "api", "request": request})
    return found.explore(folder.workspace()).values()


def test_a_trial_shows_where_the_rows_can_be(service, folder: Folder):
    """A list is shortened, so that the mark for the next page behind it can be seen."""
    service.answer = lambda path, params, headers: {"data": {"items": ROWS}, "meta": {"next": "b", "url": "/hush"}}
    signed = {"sign_in": "query", "key_name": "key", "key": "hush"}
    found = trial(service, folder, signed, path="orders", params={"since": "${run.date}"}, rows="items")
    assert (found["address"], found["status"]) == (f"{service.url}/orders?since=2026-12-26", 200)
    assert found["lists"] == [{"path": "data.items", "rows": 7}]
    assert (found["rows"], found["error"]) == (None, "The answer has no items. The lists in it: data.items")
    assert "… and 5 more" in found["text"]
    assert '"url": "/•••"' in found["text"]
    pages = {"type": "cursor", "cursor": "meta.next", "param": "after"}
    found = trial(service, folder, signed, rows="data.items", pages=pages)
    assert (found["rows"], found["next"], found["error"]) == (7, "after=b", "")
    assert found["columns"] == [{"name": "id", "type": "Int64"}, {"name": "name", "type": "String"}]


def test_a_trial_shows_a_refusal(service, folder: Folder, waits):
    service.answer = lambda path, params, headers: (429, "Too many", {"Retry-After": "1"})
    found = trial(service, folder)
    assert (found["status"], found["text"], found["rows"], found["lists"]) == (429, "Too many", None, [])
    assert "answered 429" in found["error"]
    assert (len(service.asked), waits) == (1, [])


def test_a_trial_needs_a_web_service(service, folder: Folder):
    trial(service, folder)
    for name, message in (("files", "local connection and takes no request"), ("other", "no binding")):
        with pytest.raises(DefinitionError, match=message):
            BaseExploration.parse({"type": "request", "connection": name, "request": {}}).explore(folder.workspace())
