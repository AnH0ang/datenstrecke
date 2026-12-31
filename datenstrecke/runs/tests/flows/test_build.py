import polars as pl
import pytest
from django.urls import reverse

from datenstrecke.integrations.store import store_open
from datenstrecke.projects.tests.utils import folder_of
from datenstrecke.runs.models import Pointer, Snapshot
from datenstrecke.runs.selectors.nodes import node_state_list
from datenstrecke.runs.selectors.runs import run_list
from datenstrecke.runs.tests.utils import build, edit, statuses

pytestmark = pytest.mark.django_db


def test_a_build_records_everything(shop, owner, inline, client_of):
    run = build(shop, owner, inline)
    assert run.status == "succeeded"
    assert statuses(run) == {"orders": "inlined", "sum_up": "built", "export": "built"}
    assert dict(run.nodes.values_list("node", "outputs")) == {
        "orders": ["orders"],
        "sum_up": ["totals"],
        "export": ["out"],
    }
    assert (shop.data_folder / "files/out/totals.parquet").exists()
    snapshot = Snapshot.objects.get(node="totals")
    assert (snapshot.rows, snapshot.kind, snapshot.environment) == (2, "table", "work")
    assert set(Pointer.objects.values_list("node", flat=True)) == {"totals", "out"}
    assert (run.check_results.get().node, run.check_results.get().status) == ("totals", "passed")
    client = client_of(owner)
    detail = client.get(reverse("api:runs:node-get", args=["shop", "totals"], query={"env": "work"})).json()
    assert detail["state"]["check_status"] == "passed"
    assert (detail["state"]["transform"], detail["state"]["type"]) == ("sum_up", "query")
    assert [column["name"] for column in detail["columns"]] == ["kind", "amount"]
    assert (detail["upstream"], detail["downstream"], detail["place"]) == (["orders"], ["out"], None)
    place = client.get(reverse("api:runs:node-get", args=["shop", "out"], query={"env": "work"})).json()["place"]
    assert place == {"connection": "files", "target": "out/totals.parquet", "mode": "replace", "written": True}
    assert client.get(reverse("api:runs:node-get", args=["shop", "sum_up"], query={"env": "work"})).status_code == 404
    states = {
        item["node"]: item
        for item in client.get(reverse("api:runs:node-list", args=["shop"], query={"env": "work"})).json()["nodes"]
    }
    assert {name: state["role"] for name, state in states.items()} == {
        "orders": "dataset", "totals": "dataset", "out": "dataset", "sum_up": "transform", "export": "transform",
    }  # fmt: skip
    assert (states["sum_up"]["outputs"], states["sum_up"]["last_status"]) == (["totals"], "built")
    assert (states["orders"]["type"], states["orders"]["connection"]) == ("input", "files")
    assert [item.id for item in run_list(project=shop, environment="work", filters={"node": "totals"})] == [run.id]
    export = client_of(owner).get(reverse("api:runs:node-export", args=["shop", "totals"], query={"env": "work"}))
    assert pl.read_parquet(b"".join(export.streaming_content)).height == 2


def test_a_second_build_does_nothing(shop, owner, inline):
    build(shop, owner, inline)
    run = build(shop, owner, inline)
    assert run.status == "succeeded"
    assert statuses(run) == {"orders": "inlined", "sum_up": "reused", "export": "reused"}


def test_prod_reuses_what_the_branch_built(shop, owner, inline):
    build(shop, owner, inline)
    run = build(shop, owner, inline, environment="prod")
    assert statuses(run)["sum_up"] == "reused"
    assert Snapshot.objects.filter(node="totals").count() == 1
    assert Pointer.objects.filter(node="totals").count() == 2


def test_a_failed_check_skips_what_follows(shop, owner, inline, client_of):
    build(shop, owner, inline)
    before = Pointer.objects.get(node="totals", environment="work").fingerprint
    edit(shop, owner, "- unique: [kind]", "- expr: amount > 100")
    run = build(shop, owner, inline)
    assert run.status == "failed"
    assert statuses(run) == {"orders": "inlined", "sum_up": "failed", "export": "skipped"}
    assert Pointer.objects.get(node="totals", environment="work").fingerprint == before
    state = next(item for item in node_state_list(project=shop, environment="work") if item.node == "totals")
    assert state.check_status == "failed"
    body = {"node": "totals", "violations": 0}
    response = client_of(owner).post(
        reverse("api:flows:preview-create", args=["shop"], query={"env": "work"}), body, format="json"
    )
    assert pl.read_ipc_stream(response.content).height == 2


def test_a_bound_for_a_warning_is_recorded_and_blocks_nothing(shop, owner, inline, client_of):
    edit(shop, owner, "- unique: [kind]", "- row_count: {min: 1, warn: {min: 9}}")
    run = build(shop, owner, inline)
    assert run.status == "succeeded"
    found = run.check_results.get()
    assert (found.status, found.severity, found.detail) == ("failed", "warn", "2 rows, expected at least 9")
    answer = client_of(owner).get(reverse("api:runs:check-list", args=["shop"], query={"env": "work"})).json()
    assert [item["bounds"] for item in answer["history"]] == [{"min": 1, "max": None, "warn_min": 9, "warn_max": None}]
    assert [item["severity"] for item in answer["current"]] == ["warn"]


def test_the_drift_of_every_column_stays_in_the_store(shop, owner, inline):
    edit(shop, owner, "- unique: [kind]", "- drift: {against: previous}")
    build(shop, owner, inline)
    edit(shop, owner, "SUM(amount)", "SUM(amount) * 9")
    assert build(shop, owner, inline).status == "failed"
    first, second = store_open(folder_of("shop")).history_list("work", "totals")
    assert (first.status, second.status) == ("passed", "failed")
    (check,) = second.checks
    assert {column.name: column.status for column in check.columns} == {"kind": "passed", "amount": "failed"}


def test_a_check_waits_for_the_dataset_it_compares_with(shop, owner, inline):
    edit(shop, owner, "    path: orders.parquet", "    path: orders.parquet\n    stored: true")
    edit(shop, owner, "- unique: [kind]", "- exists_in: {dataset: orders, columns: {kind: kind}}")
    run = build(shop, owner, inline)
    assert statuses(run) == {"orders": "built", "sum_up": "built", "export": "built"}
    assert (run.check_results.get().status, run.check_results.get().detail) == ("passed", "")


def test_the_datasets_of_a_step_are_recorded_together(shop, owner, inline):
    parts = """
  cut:
    type: split
    inputs: {data: orders}
    outputs: {a: first, b: second}
    into: {a: 0.5, b: 0.5}
    by: [id]
"""
    edit(shop, owner, "\n  export:", parts + "\n  export:")
    run = build(shop, owner, inline)
    assert (run.status, run.nodes.get(node="cut").outputs) == ("succeeded", ["first", "second"])
    first, second = Pointer.objects.get(node="first"), Pointer.objects.get(node="second")
    assert first.fingerprint == second.fingerprint == run.nodes.get(node="cut").fingerprint
    assert first.snapshot.rows + second.snapshot.rows == 3


def test_a_disabled_step_is_kept_and_so_is_what_needs_it(shop, owner, inline):
    edit(shop, owner, "  sum_up:\n", "  sum_up:\n    enabled: false\n")
    run = build(shop, owner, inline, targets=["orders+"])
    assert (run.status, run.targets) == ("succeeded", ["orders+"])
    assert statuses(run) == {"orders": "inlined", "sum_up": "kept", "export": "kept"}
    assert dict(run.nodes.values_list("node", "reason"))["export"].startswith("needs sum_up")
    assert not Pointer.objects.exists()


def test_a_dataset_that_reads_only_what_has_changed_says_so(shop, owner, inline, client_of):
    several = "path: '*.parquet'\n    file_column: file\n    incremental: true"
    edit(shop, owner, "path: orders.parquet", several)
    build(shop, owner, inline)
    pl.DataFrame({"id": [4], "kind": ["b"], "amount": [4.0]}).write_parquet(shop.data_folder / "files/orders_2.parquet")
    run = build(shop, owner, inline)
    assert statuses(run)["orders"] == "built"
    detail = client_of(owner).get(reverse("api:runs:node-get", args=["shop", "orders"], query={"env": "work"})).json()
    assert detail["files"] == {"read": 1, "kept": 1, "gone": 0}
    assert detail["state"]["snapshot"]["rows"] == 4
