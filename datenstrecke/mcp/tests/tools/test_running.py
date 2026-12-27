"""What an agent does to build and to look at the results, against the real API."""

import time
from types import SimpleNamespace

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from datenstrecke.integrations import temporal
from datenstrecke.mcp.tools import runs
from datenstrecke.mcp.tools.datasets import connection_browse, connection_list, dataset_get, dataset_list
from datenstrecke.mcp.tools.flows import preview_create
from datenstrecke.mcp.tools.models import model_get, model_pointer_move
from datenstrecke.mcp.tools.runs import log_get, run_cancel, run_create, run_get, run_list
from datenstrecke.registry.tests.factories import ModelFactory
from datenstrecke.runs.models import Run
from datenstrecke.runs.tests.factories import ApprovalFactory, RunFactory
from datenstrecke.runs.tests.utils import edit


def clock(sleep):
    """The module `time` for the tools alone. The engine sleeps as well while it builds."""
    return SimpleNamespace(monotonic=time.monotonic, sleep=sleep)


def test_a_build_is_followed_to_its_end(api, inline, monkeypatch):
    run = run_create(api, "work")
    assert run["status"] == "queued"
    monkeypatch.setattr(runs, "time", clock(lambda seconds: inline(run["id"])))
    found = run_get(api, run["id"], "work", wait=50)
    assert (found["status"], found["checks"], found["approvals"]) == ("succeeded", [], [])
    assert {step["node"]: step["status"] for step in found["steps"]} == {
        "orders": "inlined", "sum_up": "built", "export": "built",
    }  # fmt: skip
    assert [item["id"] for item in run_list(api, "work", ["succeeded"])["runs"]] == [run["id"]]
    assert run_list(api)["runs"] == []

    totals = next(item for item in dataset_list(api, "work")["datasets"] if item["node"] == "totals")
    assert (totals["rows"], totals["transform"], totals["check_status"]) == (2, "sum_up", "passed")
    detail = dataset_get(api, "totals", "work")
    assert (detail["upstream"], detail["downstream"], len(detail["history"])) == (["orders"], ["out"], 1)
    assert [column["name"] for column in detail["columns"]] == ["kind", "amount"]
    assert sorted(preview_create(api, "totals", "work")["rows"]) == [["a", 4.0], ["b", 2.0]]


def test_a_failed_check_shows_its_rows(api, shop, owner, inline):
    edit(shop, owner, "- unique: [kind]", "- expr: amount > 3")
    run = run_create(api, "work")
    inline(run["id"])
    found = run_get(api, run["id"], "work")
    assert (found["status"], [check["node"] for check in found["checks"]]) == ("failed", ["totals"])
    assert isinstance(log_get(api, run["id"], "work", "sum_up")["text"], str)
    broken = preview_create(api, "totals", "work", violations=found["checks"][0]["index"])
    assert broken["rows"] == [["b", 2.0]]


def test_a_run_that_waits_for_a_person_is_reported_at_once(api, shop, monkeypatch):
    run = RunFactory(project=shop, status=Run.Status.RUNNING)
    ApprovalFactory(run=run, node="totals")
    monkeypatch.setattr(runs, "time", clock(lambda seconds: pytest.fail("It waited")))
    found = run_get(api, str(run.id), "work", wait=50)
    assert found["approvals"] == [{"node": "totals", "status": "waiting"}]


def test_a_run_is_cancelled(api, shop, monkeypatch):
    monkeypatch.setattr(temporal, "workflow_cancel", lambda id: None)
    run = RunFactory(project=shop)
    assert run_cancel(api, str(run.id), "work")["id"] == str(run.id)
    with pytest.raises(ToolError, match="not_found"):
        run_get(api, str(run.id), "main")


def test_connections_are_listed_and_browsed(api, inline):
    connection = connection_list(api)["connections"][0]
    assert (connection["name"], connection["used_by"]) == ("files", ["orders", "out"])
    assert {binding["type"] for binding in connection["bindings"]} == {"local"}
    assert [entry["path"] for entry in connection_browse(api, "files", "work")["entries"]] == ["orders.parquet"]


def test_a_version_of_a_model_is_made_current(api, shop):
    model = {
        "version": "3", "run_id": "r1", "task": "binary", "target": "churned", "features": ["age"], "params": {},
        "metric": "auc", "trained_on": "train@f0", "lock": "abc",
    }  # fmt: skip
    report = {"importance": [["age", 0.6]]}
    manifest = {"metrics": {"auc": 0.9}, "model": model, "output": None, "report": report}
    snapshot = ModelFactory(project=shop, manifest=manifest)
    version = model_get(api, snapshot.node)["versions"][0]
    assert (version["fingerprint"], version["metrics"], version["importance"]) == (
        snapshot.fingerprint, {"auc": 0.9}, [["age", 0.6]],
    )  # fmt: skip
    assert "environments" not in version
    model_pointer_move(api, snapshot.node, version["fingerprint"], "main")
    assert model_get(api, snapshot.node)["versions"][0]["environments"] == ["prod"]
