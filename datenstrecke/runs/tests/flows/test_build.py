import polars as pl
import pytest
from django.urls import reverse

from datenstrecke.engine.executor import plan_run
from datenstrecke.engine.local import LocalProject
from datenstrecke.engine.plan import plan_create
from datenstrecke.projects import repositories
from datenstrecke.runs.models import Pointer, Snapshot
from datenstrecke.runs.selectors.nodes import node_state_list
from datenstrecke.runs.selectors.runs import run_list
from datenstrecke.runs.tests.utils import build, edit, statuses

pytestmark = pytest.mark.django_db


@pytest.fixture
def engine() -> None:
    """The engine runs in a process of its own here, as on a worker."""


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


def test_server_and_command_line_agree(shop, owner, inline, tmp_path):
    """Executor parity: the same files give the same statuses and fingerprints on both sides."""
    run = build(shop, owner, inline)
    root = tmp_path / "shop"
    for path, text in repositories.files_read("shop", "work").items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text)
    (root / "connections.yaml").write_text(f"files: {{type: local, root: {shop.data_folder / 'files'}}}\n")
    local = LocalProject(root, "work")
    workspace = local.workspace()
    plan = plan_create(workspace, [])
    results = plan_run(workspace, plan, publish=local.publish)
    assert {result.node: result.status for result in results} == statuses(run)
    assert {step.node: step.fingerprint for step in plan.steps} == dict(run.nodes.values_list("node", "fingerprint"))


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


def test_an_error_in_a_step_is_explained(shop, owner, inline):
    (shop.data_folder / "files/orders.parquet").write_bytes(b"not parquet")
    run = build(shop, owner, inline)
    assert run.status == "failed"
    assert run.nodes.get(node="sum_up").error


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
