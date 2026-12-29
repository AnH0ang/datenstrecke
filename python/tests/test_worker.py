"""What a process does for the engine, one errand at a time. The engine is a stand-in here."""

import io
import os
from pathlib import Path
from typing import Any

import httpx
import polars as pl
import pytest

from datenstrecke import worker
from datenstrecke.bridge import Bridge
from datenstrecke.errors import DefinitionError, StepError

ORDERS = pl.DataFrame({"id": [1, 2], "amount": [10.0, 20.0]})
ENVIRONMENT = {
    "DATENSTRECKE_BRIDGE": "http://engine",
    "DATENSTRECKE_BRIDGE_TOKEN": "secret",
    "DATENSTRECKE_WARM": "json,no_such_module",
}


class Engine:
    """Answers the addresses that a process asks, and remembers what it is sent."""

    def __init__(self, told: dict[str, Any], tables: dict[str, pl.DataFrame]) -> None:
        self.told, self.tables = told, tables
        self.waited = False
        self.sent: dict[str, pl.DataFrame] = {}
        self.reply: dict[str, Any] = {}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer secret"
        path = request.url.path
        if path == "/errands/next":
            if self.reply:
                return httpx.Response(410)
            # At first there is nothing to do.
            self.waited, waited = True, self.waited
            return httpx.Response(200, json=self.told) if waited else httpx.Response(204)
        name = path.rsplit("/", 1)[1]
        if request.method == "GET":
            rows = io.BytesIO()
            self.tables[name].write_ipc(rows)
            return httpx.Response(200, content=rows.getvalue())
        if request.method == "PUT":
            self.sent[name] = pl.read_ipc(request.read())
            return httpx.Response(201)
        self.reply = httpx.Response(200, content=request.read()).json()
        return httpx.Response(204)


@pytest.fixture
def errand(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    """Lets the process do one errand, and gives the engine with what came back."""

    def run(kind: str, settings: dict[str, Any], tables: dict[str, pl.DataFrame] | None = None) -> Engine:
        params = {"day": {"moment": "day", "at": "2026-01-02"}, "at": {"moment": "time", "at": "2026-01-02T03:04:00"}}
        engine = Engine(
            {
                "id": "e1",
                "kind": kind,
                "settings": settings,
                "context": {"run_date": "2026-12-26", "environment": "dev", "params": {**params, "n": 3}},
                "tables": list(tables or {}),
                "models": {},
                "tags": {},
                "place": {"folder": str(tmp_path), "tracking": {"uri": f"sqlite:///{tmp_path / 'mlflow.db'}"}},
            },
            tables or {},
        )
        monkeypatch.setattr(httpx.HTTPTransport, "handle_request", lambda _, request: engine(request))
        for name, value in ENVIRONMENT.items():
            monkeypatch.setenv(name, value)
        worker.main()
        return engine

    return run


CODE = """\
import polars as pl
from datenstrecke import Context


def double(orders: pl.DataFrame, ctx: Context, *, by: int = 2) -> pl.DataFrame:
    return orders.with_columns(pl.col("amount") * by, day=ctx.params["day"], at=ctx.params["at"], run=ctx.run_date)
"""


def test_a_step_gets_its_rows_and_sends_them_back(errand: Any) -> None:
    engine = errand("step", {"code": CODE, "params": {"by": 3}, "outputs": {"data": "x"}}, {"orders": ORDERS})
    assert engine.reply["tables"] == ["data"]
    assert engine.sent["data"]["amount"].to_list() == [30, 60]
    assert engine.sent["data"].schema["day"] == pl.Date
    assert engine.sent["data"].schema["at"] == pl.Datetime("us")
    # The code of a project does not find the way to the engine.
    assert "DATENSTRECKE_BRIDGE_TOKEN" not in os.environ


def test_the_rows_do_not_stay_on_the_disk(errand: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    errand("step", {"code": CODE, "outputs": {"data": "x"}}, {"orders": ORDERS})
    assert list(tmp_path.glob("datenstrecke-*/*.arrow")) == []


@pytest.mark.parametrize(
    ("kind", "settings", "reply"),
    [
        (
            "check",
            {"code": CODE.replace("DataFrame", "LazyFrame").replace(', day=ctx', ', nope=pl.col("amuont"), day=ctx'),
             "outputs": {"data": "x"}},
            {"error": "Column amuont not found. Did you mean amount?", "retryable": False},
        ),
        (
            "step",
            {"code": CODE, "params": {"to": 3}, "outputs": {"data": "x"}},
            {"error": "double has no argument to", "field": "params.to"},
        ),
        (
            "step",
            {"code": CODE, "outputs": {"rows": "x"}},
            {"error": "The function gives the outputs data", "field": "outputs"},
        ),
        ("step", {"code": "x = 1"}, {"error": "The code has no function with type hints", "field": "code"}),
        (
            "step",
            {"code": CODE.replace("* by", "* by.nope"), "outputs": {"data": "x"}},
            {"error": "AttributeError: 'int' object has no attribute 'nope'", "retryable": False},
        ),
        ("settings", {"type": "train", "target": "ok", "estimator": "nowhere.Tree"},
         {"error": "Cannot import the estimator nowhere.Tree: the project has no package nowhere. Add it with "
          "`uv add nowhere`", "field": "estimator"}),
    ],
)  # fmt: skip
def test_what_goes_wrong_is_told_to_the_engine(errand: Any, kind: str, settings: dict, reply: dict) -> None:
    assert errand(kind, settings, {"orders": ORDERS}).reply == {**reply, "stays": True}


def test_a_process_ends_when_it_has_grown(monkeypatch: pytest.MonkeyPatch) -> None:
    assert worker.stays(None)
    monkeypatch.setattr(worker, "MOST", worker.memory())
    assert not worker.stays(None)


@pytest.mark.parametrize(
    ("error", "told"),
    [
        (DefinitionError("wrong", field="at"), {"error": "wrong", "field": "at"}),
        (StepError("no rows"), {"error": "no rows", "retryable": False}),
        (ValueError("too few\nrows"), {"error": "too few", "retryable": False}),
        (ConnectionError("busy"), {"error": "ConnectionError: busy", "retryable": True}),
        (KeyError(), {"error": "KeyError", "retryable": False}),
    ],
)
def test_only_what_may_pass_by_itself_is_tried_again(error: Exception, told: dict) -> None:
    assert worker.refusal(error) == told


def test_a_place_outside_is_written_read_and_asked_for_its_state(errand: Any, tmp_path: Path) -> None:
    lake = {"connection": {"type": "local", "root": str(tmp_path)}, "place": {"path": "orders", "format": "delta"}}
    assert errand("state", lake).reply["value"] == "version None"
    assert errand("write", lake, {"data": ORDERS}).reply["tables"] == []
    assert errand("state", lake).reply["value"] == "version 0"
    assert errand("read", lake).sent["data"].equals(ORDERS)


def test_the_tables_of_a_catalog_are_listed(errand: Any, tmp_path: Path) -> None:
    given = {"type": "iceberg", "uri": f"sqlite:///{tmp_path / 'c.db'}", "warehouse": f"file://{tmp_path / 'lake'}"}
    errand("write", {"connection": given, "place": {"table": "shop.orders"}}, {"data": ORDERS})
    found = errand("browse", {"connection": given, "prefix": "shop"}).reply["value"]
    assert found == [{"name": "shop.orders", "path": "shop.orders", "kind": "table", "size": None}]


def test_a_bridge_waits_for_something_to_do() -> None:
    engine = Engine({"id": "e1"}, {})
    client = httpx.Client(base_url="http://engine", transport=httpx.MockTransport(engine))
    client.headers["Authorization"] = "Bearer secret"
    assert Bridge(client).next() == {"id": "e1"}


COUNTING = """\
import os
import threading

import polars as pl
from steps.shared import SEEN


def count(orders: pl.DataFrame, *, mark: str = "", threads: int = 0) -> pl.DataFrame:
    SEEN.append(1)
    if mark:
        os.environ["LEFT_BEHIND"] = mark
    for _ in range(threads):
        threading.Thread(target=threading.Event().wait, args=(5,), daemon=True).start()
    return orders.with_columns(seen=len(SEEN))
"""


@pytest.mark.parametrize(
    ("params", "stays"), [({}, True), ({"mark": "x"}, False), ({"threads": 1}, False)], ids=["clean", "env", "thread"]
)
def test_a_step_notices_nothing_of_the_one_before(errand: Any, tmp_path: Path, params: dict, stays: bool) -> None:
    (tmp_path / "steps").mkdir()
    (tmp_path / "steps/shared.py").write_text("SEEN = []\n")
    for _ in range(2):
        engine = errand("step", {"code": COUNTING, "params": params, "outputs": {"data": "x"}}, {"orders": ORDERS})
        assert engine.sent["data"]["seen"].to_list() == [1, 1]
        assert engine.reply["stays"] == stays
        os.environ.pop("LEFT_BEHIND", None)
