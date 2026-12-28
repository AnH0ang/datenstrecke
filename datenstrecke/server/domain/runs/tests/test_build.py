import polars as pl
from sqlalchemy import select

from datenstrecke.server.db import models as m
from datenstrecke.server.tests.client import got, posted
from datenstrecke.server.tests.work import build, edit, statuses, steps_of

NODES = "/projects/shop/nodes"


async def pointers(session, environment="work"):
    """Dataset to what an environment points at."""
    rows = await session.execute(
        select(m.Pointer, m.Snapshot)
        .join(m.Snapshot, m.Snapshot.id == m.Pointer.snapshot_id)
        .where(m.Pointer.environment == environment)
    )
    return {pointer.node: snapshot for pointer, snapshot in rows}


async def test_a_build_records_everything(shop, owner, inline, client_of, db_session):
    run = await build(db_session, shop, owner, inline)
    assert run.status == "succeeded"
    assert await statuses(db_session, run) == {"orders": "inlined", "sum_up": "built", "export": "built"}
    outputs = {name: step.outputs for name, step in (await steps_of(db_session, run)).items()}
    assert outputs == {"orders": ["orders"], "sum_up": ["totals"], "export": ["out"]}
    assert (shop.data_folder / "files/out/totals.parquet").exists()
    current = await pointers(db_session)
    assert current.keys() == {"totals", "out"}
    totals = current["totals"]
    assert (totals.rows, totals.kind, totals.environment, totals.run_id) == (2, "table", "work", run.id)
    assert (totals.summary["columns"], totals.duration > 0) == (["kind", "amount"], True)

    client = await client_of(owner)
    detail = await got(client, f"{NODES}/totals?env=work")
    assert [(check["node"], check["status"]) for check in detail["check_history"]] == [("totals", "passed")]
    assert (detail["state"]["check_status"], detail["state"]["transform"]) == ("passed", "sum_up")
    assert [column["name"] for column in detail["columns"]] == ["kind", "amount"]
    assert [item["fingerprint"] for item in detail["history"]] == [totals.fingerprint]
    assert (detail["upstream"], detail["downstream"], detail["place"]) == (["orders"], ["out"], None)
    place = (await got(client, f"{NODES}/out?env=work"))["place"]
    assert place == {"connection": "files", "target": "out/totals.parquet", "mode": "replace", "written": True}
    states = {item["node"]: item for item in (await got(client, f"{NODES}?env=work"))["nodes"]}
    assert {name: state["role"] for name, state in states.items()} == {
        "orders": "dataset", "totals": "dataset", "out": "dataset", "sum_up": "transform", "export": "transform",
    }  # fmt: skip
    assert (states["sum_up"]["outputs"], states["sum_up"]["last_status"]) == (["totals"], "built")
    assert (states["sum_up"]["last_run"], states["sum_up"]["last_duration"] > 0) == (str(run.id), True)
    assert (states["orders"]["type"], states["orders"]["connection"]) == ("input", "files")
    assert (states["totals"]["columns"], states["totals"]["snapshot"]["run"]) == (["kind", "amount"], str(run.id))
    listed = (await got(client, "/projects/shop/runs?env=work&node=totals"))["results"]
    assert [(item["id"], item["node_count"], item["node_done"]) for item in listed] == [(str(run.id), 2, 2)]
    export = await client.get(f"{NODES}/totals/data?env=work")
    assert pl.read_parquet(export.content).height == 2


async def test_a_second_build_does_nothing(shop, owner, inline, db_session):
    await build(db_session, shop, owner, inline)
    run = await build(db_session, shop, owner, inline)
    assert run.status == "succeeded"
    assert await statuses(db_session, run) == {"orders": "inlined", "sum_up": "reused", "export": "reused"}


async def test_prod_reuses_what_the_branch_built(shop, owner, inline, db_session):
    await build(db_session, shop, owner, inline)
    run = await build(db_session, shop, owner, inline, environment="prod")
    assert (await statuses(db_session, run))["sum_up"] == "reused"
    work, prod = await pointers(db_session), await pointers(db_session, "prod")
    assert work["totals"].id == prod["totals"].id


async def test_a_failed_check_skips_what_follows(shop, owner, inline, client_of, db_session):
    await build(db_session, shop, owner, inline)
    before = (await pointers(db_session))["totals"].fingerprint
    await edit(shop, owner, "- unique: [kind]", "- expr: amount > 100")
    run = await build(db_session, shop, owner, inline)
    assert run.status == "failed"
    assert await statuses(db_session, run) == {"orders": "inlined", "sum_up": "failed", "export": "skipped"}
    assert (await pointers(db_session))["totals"].fingerprint == before
    client = await client_of(owner)
    states = {item["node"]: item for item in (await got(client, f"{NODES}?env=work"))["nodes"]}
    assert states["totals"]["check_status"] == "failed"
    checks = await got(client, "/projects/shop/checks?env=work")
    assert [check["status"] for check in checks["current"]] == ["failed"]
    assert [check["status"] for check in checks["history"]] == ["passed", "failed"]
    response = await client.post("/projects/shop/preview?env=work", json={"node": "totals", "violations": 0})
    assert pl.read_ipc_stream(response.content).height == 2


async def test_the_datasets_of_a_step_are_recorded_together(shop, owner, inline, db_session):
    parts = """
  cut:
    type: split
    inputs: {data: orders}
    outputs: {a: first, b: second}
    into: {a: 0.5, b: 0.5}
    by: [id]
"""
    await edit(shop, owner, "\n  export:", parts + "\n  export:")
    run = await build(db_session, shop, owner, inline)
    cut = (await steps_of(db_session, run))["cut"]
    assert (run.status, cut.outputs) == ("succeeded", ["first", "second"])
    current = await pointers(db_session)
    assert current["first"].fingerprint == current["second"].fingerprint == cut.fingerprint
    assert current["first"].rows + current["second"].rows == 3


async def test_a_disabled_step_is_kept_and_so_is_what_needs_it(shop, owner, inline, db_session):
    await edit(shop, owner, "  sum_up:\n", "  sum_up:\n    enabled: false\n")
    run = await build(db_session, shop, owner, inline, targets=["orders+"])
    assert (run.status, run.targets) == ("succeeded", ["orders+"])
    steps = await steps_of(db_session, run)
    assert {name: step.status for name, step in steps.items()} == {
        "orders": "inlined",
        "sum_up": "kept",
        "export": "kept",
    }
    assert steps["export"].reason.startswith("needs sum_up")
    assert await pointers(db_session) == {}


async def test_a_build_is_asked_for_over_the_api(shop, owner, inline, client_of):
    client = await client_of(owner)
    made = await posted(client, "/projects/shop/build?env=work", targets=["totals"], run_date="2026-01-31")
    assert (made["status"], made["starter"], made["targets"]) == ("queued", "Olga", ["totals"])
    assert await inline(made["id"]) == "succeeded"
    detail = await got(client, f"/projects/shop/runs/{made['id']}?env=work")
    assert (detail["status"], detail["run_date"]) == ("succeeded", "2026-01-31")
    assert [check["status"] for check in detail["checks"]] == ["passed"]
    assert detail["usual_durations"].keys() == {"sum_up"}
    log = await got(client, f"/projects/shop/runs/{made['id']}/logs?env=work&node=sum_up")
    assert log["cursor"] > 0
    again = await got(client, f"/projects/shop/runs/{made['id']}/logs?env=work&node=sum_up&after={log['cursor']}")
    assert again == {"text": "", "cursor": log["cursor"]}
    missing = await client.get(f"/projects/shop/runs/{made['id']}/logs?env=work&node=nope")
    assert missing.status_code == 404
