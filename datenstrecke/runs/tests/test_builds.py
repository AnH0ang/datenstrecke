"""Builds through the services, with the engine in a real subprocess and Temporal replaced."""

from datetime import timedelta

import polars as pl
import pytest
from django.utils import timezone

from datenstrecke.conftest import FLOW
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.executor import plan_run
from datenstrecke.engine.local import LocalProject
from datenstrecke.engine.plan import plan_create
from datenstrecke.projects import repositories
from datenstrecke.projects.models import Project
from datenstrecke.projects.services.commits import FileWrite, commit_create
from datenstrecke.projects.services.projects import project_delete
from datenstrecke.runs.models import Approval, Pointer, Run, Snapshot
from datenstrecke.runs.selectors.inbox import inbox_list
from datenstrecke.runs.selectors.nodes import node_state_list
from datenstrecke.runs.selectors.runs import run_list
from datenstrecke.runs.selectors.triggers import trigger_list
from datenstrecke.runs.services.approvals import approval_apply, approval_decide
from datenstrecke.runs.services.nodes import node_execute
from datenstrecke.runs.services.publishing import branch_publish
from datenstrecke.runs.services.runs import run_create, run_finish
from datenstrecke.runs.services.snapshots import snapshots_collect
from datenstrecke.runs.services.triggers import trigger_fire, trigger_pause

pytestmark = pytest.mark.django_db


def build(project, actor, inline, environment="work", **options):
    run = run_create(project=project, environment=environment, actor=actor, **options)
    inline(str(run.id))
    run.refresh_from_db()
    return run


def statuses(run):
    return dict(run.nodes.values_list("node", "status"))


def edit(project, actor, old, new, path="flows/main.yaml"):
    hashes = {file.path: file.hash for file in repositories.file_list("shop", "work")}
    text = repositories.file_read("shop", "work", path)[0]
    assert old in text
    file = FileWrite(path=path, content=text.replace(old, new), base_hash=hashes[path])
    return commit_create(project=project, branch="work", message="Edit", files=[file], actor=actor)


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
    detail = client.get("/api/v1/projects/shop/nodes/totals?env=work").json()
    assert detail["state"]["check_status"] == "passed"
    assert (detail["state"]["transform"], detail["state"]["type"]) == ("sum_up", "query")
    assert [column["name"] for column in detail["columns"]] == ["kind", "amount"]
    assert (detail["upstream"], detail["downstream"], detail["place"]) == (["orders"], ["out"], None)
    place = client.get("/api/v1/projects/shop/nodes/out?env=work").json()["place"]
    assert place == {"connection": "files", "target": "out/totals.parquet", "mode": "replace", "written": True}
    assert client.get("/api/v1/projects/shop/nodes/sum_up?env=work").status_code == 404
    states = {item["node"]: item for item in client.get("/api/v1/projects/shop/nodes?env=work").json()["nodes"]}
    assert {name: state["role"] for name, state in states.items()} == {
        "orders": "dataset", "totals": "dataset", "out": "dataset", "sum_up": "transform", "export": "transform",
    }  # fmt: skip
    assert (states["sum_up"]["outputs"], states["sum_up"]["last_status"]) == (["totals"], "built")
    assert (states["orders"]["type"], states["orders"]["connection"]) == ("input", "files")
    assert [item.id for item in run_list(project=shop, environment="work", node="totals")] == [run.id]
    export = client_of(owner).get("/api/v1/projects/shop/nodes/totals/data?env=work")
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
    response = client_of(owner).post("/api/v1/projects/shop/preview?env=work", body, format="json")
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


def test_an_approval_holds_the_pointer(shop, owner, inline):
    edit(shop, owner, "- unique: [kind]", "- unique: [kind]\n      - approval: work")
    run = run_create(project=shop, environment="work", actor=owner)
    assert inline(str(run.id)) == "waiting"
    assert run.nodes.get(node="sum_up").status == "waiting"
    assert not Pointer.objects.filter(node="totals").exists()
    assert (inbox_list(user=owner)[0].kind, inbox_list(user=owner)[0].node) == ("approval", "totals")
    approval_decide(run=run, node="totals", approve=True, comment="fine", actor=owner)
    # The workflow takes the decision and runs the step once more, which publishes the snapshot it finds.
    assert approval_apply(run_id=str(run.id), node="sum_up") == "approved"
    assert node_execute(run_id=str(run.id), node="sum_up", beat=lambda: None) == "good"
    assert run.nodes.get(node="sum_up").status == "built"
    assert Pointer.objects.get(node="totals").moved_by == owner
    assert node_execute(run_id=str(run.id), node="export", beat=lambda: None) == "good"
    assert run_finish(run_id=str(run.id), cancelled=False) == "succeeded"
    # The decision stays with the snapshot, so nobody is asked twice.
    again = build(shop, owner, inline)
    assert again.status == "succeeded"
    assert Approval.objects.count() == 1


def test_a_rejection_fails_the_step(shop, owner, inline):
    edit(shop, owner, "- unique: [kind]", "- approval: work")
    run = run_create(project=shop, environment="work", actor=owner)
    inline(str(run.id))
    approval_decide(run=run, node="totals", approve=False, comment="too few rows", actor=owner)
    assert approval_apply(run_id=str(run.id), node="sum_up") == "failed"
    assert run.nodes.get(node="sum_up").error == "totals rejected by Olga: too few rows"
    assert not Pointer.objects.filter(node="totals").exists()
    with pytest.raises(ApplicationError, match="does not wait"):
        approval_decide(run=run, node="totals", approve=True, comment="", actor=owner)


def test_unsaved_edits_can_be_checked_and_previewed(shop, owner, inline, client_of):
    client = client_of(owner)
    overrides = {"flows/main.yaml": FLOW.replace("SUM(amount)", "SUM(amuont)")}
    checked = client.post("/api/v1/projects/shop/check?env=work", {"overrides": overrides}, format="json").json()
    assert checked["diagnostics"][0]["message"] == "Column amuont not found. Did you mean amount?"
    assert (checked["diagnostics"][0]["node"], checked["diagnostics"][0]["line"]) == ("sum_up", 22)
    overrides = {"flows/main.yaml": FLOW.replace("SUM(amount)", "MAX(amount)")}
    assert checked["schemas"]["orders"] == {"id": "Int64", "kind": "String", "amount": "Float64"}
    body = {"node": "sum_up", "ops": 1, "overrides": overrides}
    response = client.post("/api/v1/projects/shop/preview?env=work", body, format="json")
    assert sorted(pl.read_ipc_stream(response.content)["amount"]) == [2.0, 3.0]
    refused = {"node": "totals", "overrides": {"steps/x.py": "import os"}}
    assert client.post("/api/v1/projects/shop/preview?env=work", refused, format="json").status_code == 400


def test_the_state_of_the_graph_has_reasons(shop, owner, inline, client_of):
    build(shop, owner, inline)
    edit(shop, owner, "SUM(amount)", "MAX(amount)")
    checked = client_of(owner).post("/api/v1/projects/shop/check?env=work", {}, format="json").json()
    assert (checked["steps"]["sum_up"]["reason"], checked["steps"]["sum_up"]["outputs"]) == (
        "definition changed",
        ["totals"],
    )
    assert checked["steps"]["export"]["reason"] == "upstream rebuilt: totals"


def test_publishing_checks_prod_and_syncs_triggers(shop, owner, inline):
    manifest = repositories.file_read("shop", "work", "datenstrecke.yaml")[0]
    trigger = '\ntriggers:\n  nightly:\n    cron: "0 5 * * *"\n    build: [out]\n'
    hashes = {file.path: file.hash for file in repositories.file_list("shop", "work")}
    files = [FileWrite("datenstrecke.yaml", manifest + trigger, hashes["datenstrecke.yaml"])]
    commit_create(project=shop, branch="work", message="Schedule", files=files, actor=owner)
    _, run = branch_publish(project=shop, branch="work", build=True, actor=owner)
    assert run.environment == "prod"
    assert list(inline.schedules) == ["trigger:shop:nightly"]
    trigger_pause(project=shop, name="nightly", paused=True)
    assert inline.schedules["trigger:shop:nightly"]["paused"]
    assert trigger_list(project=shop)[0][0].paused


def test_publishing_refuses_what_fails_in_prod(shop, owner, inline):
    edit(shop, owner, "SUM(amount)", "SUM(nope)")
    with pytest.raises(ApplicationError, match="The check in prod failed"):
        branch_publish(project=shop, branch="work", build=False, actor=owner)


def test_a_trigger_with_nothing_to_do_records_no_run(shop, owner, inline):
    test_publishing_checks_prod_and_syncs_triggers(shop, owner, inline)
    Run.objects.all().delete()
    first = trigger_fire(slug="shop", name="nightly", scheduled_at=timezone.now())
    assert inline(first) == "succeeded"
    assert Run.objects.get().created_by.label == "trigger"
    second = trigger_fire(slug="shop", name="nightly", scheduled_at=timezone.now())
    assert inline(second) == "nothing"
    assert Run.objects.count() == 1


def test_unknown_targets_and_parameters_are_refused(shop, owner):
    with pytest.raises(ApplicationError, match="No dataset, transform or flow nope"):
        run_create(project=shop, environment="work", actor=owner, targets=["nope"])


def test_a_project_takes_its_runs_and_snapshots_along(shop, owner, inline, django_capture_on_commit_callbacks):
    build(shop, owner, inline)
    assert Pointer.objects.exists()
    with django_capture_on_commit_callbacks(execute=True):
        project_delete(project=shop)
    assert not any(model.objects.exists() for model in (Project, Snapshot, Pointer, Run))
    assert not repositories.repository_path("shop").exists()


def test_retention_keeps_what_is_used(shop, owner, inline):
    shop.keep_snapshots, shop.keep_days = 1, 7
    shop.save()
    build(shop, owner, inline)
    for name in ("MAX", "MIN", "AVG"):
        edit(shop, owner, {"MAX": "SUM", "MIN": "MAX", "AVG": "MIN"}[name] + "(amount)", f"{name}(amount)")
        build(shop, owner, inline)
    assert snapshots_collect(project=shop) == 0
    later = timezone.now() + timedelta(days=8)
    assert snapshots_collect(project=shop, now=later) == 6
    assert Snapshot.objects.filter(node="totals").count() == 1
    assert not build(shop, owner, inline).nodes.exclude(status__in=["reused", "inlined"]).exists()


def test_flow_tests_run_on_the_server(shop, owner, inline, client_of):
    files = [
        FileWrite(
            "tests/main.yaml", "sums:\n  transform: sum_up\n  inputs: {data: in.csv}\n  expect: {data: out.csv}\n"
        ),
        FileWrite("tests/in.csv", "id,kind,amount\n1,a,1.0\n2,a,2.0\n"),
        FileWrite("tests/out.csv", "kind,amount\na,4.0\n"),
    ]
    commit_create(project=shop, branch="work", message="Test", files=files, actor=owner)
    found = client_of(owner).post("/api/v1/projects/shop/tests?env=work").json()["tests"]
    assert [(item["name"], item["transform"], item["passed"]) for item in found] == [("sums", "sum_up", False)]
