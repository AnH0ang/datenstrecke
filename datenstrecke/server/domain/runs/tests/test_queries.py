"""What lists show, for rows that are made here and not by a build."""

from datetime import timedelta

import pytest

from datenstrecke.server.db.base import now
from datenstrecke.server.domain.access.principal import principal_of
from datenstrecke.server.domain.projects.services.branches import BranchService
from datenstrecke.server.domain.runs.queries.branches import branches_read
from datenstrecke.server.domain.runs.queries.checks import check_history, checks_latest
from datenstrecke.server.domain.runs.queries.inbox import inbox_read
from datenstrecke.server.domain.runs.queries.pools import pools_read
from datenstrecke.server.domain.runs.queries.runs import run_read
from datenstrecke.server.domain.runs.schemas import PoolInput
from datenstrecke.server.domain.runs.services.pools import PoolService
from datenstrecke.server.integrations import temporal
from datenstrecke.server.lib.exceptions import ApplicationError, NotFoundError
from datenstrecke.server.tests.client import got, posted, problem
from datenstrecke.server.tests.database import queries_counted

RUNS = "/projects/shop/runs?env=work"


async def test_branches_know_what_their_environment_holds(shop, make, db_session):
    moment = now()
    await make.snapshot(shop, size=10)
    await make.snapshot(shop, size=5)
    await make.snapshot(size=100)
    for status, ago in (("built", 2), ("failed", 1), ("reused", 0)):
        await make.step(await make.run(shop), status=status, finished_at=moment - timedelta(hours=ago))
    await make.step(await make.run(shop, status="running"), status="waiting")
    main, work = await branches_read(db_session, shop)
    assert (main.name, main.environment, main.protected) == ("main", "prod", True)
    assert (main.storage, main.last_built_at) == (0, None)
    assert (work.name, work.environment, work.protected) == ("work", "work", False)
    assert (work.storage, work.last_built_at) == (15, moment - timedelta(hours=1))


async def test_more_branches_need_no_more_queries(shop, db_session):
    for name in ("one", "two", "three"):
        await BranchService(db_session).make(shop, name)
    with queries_counted() as queries:
        assert len(await branches_read(db_session, shop)) == 5
    assert len(queries) == 1


async def test_the_newest_run_of_each_dataset_counts(make, db_session):
    project = await make.project()
    first, second = await make.run(project), await make.run(project)
    old = await make.check(first, node="totals", status="failed")
    other = await make.check(first, node="orders")
    new = [await make.check(second, node="totals", index=index) for index in (1, 0)]
    elsewhere = await make.run(project, environment="prod")
    await make.check(elsewhere, node="totals")
    latest = await checks_latest(db_session, project, "work")
    assert {node: [check.index for check in checks] for node, checks in latest.items()} == {
        "orders": [other.index],
        "totals": [0, 1],
    }
    history = await check_history(db_session, project, "work", node="totals")
    assert [check.created_at for check in history] == [check.created_at for check in (old, *new)]
    assert await checks_latest(db_session, await make.project(), "work") == {}


async def test_a_dataset_is_known_before_its_first_build(shop, owner, client_of):
    client = await client_of(owner)
    out = await got(client, "/projects/shop/nodes/out?env=work")
    assert (out["state"]["check_status"], out["columns"], out["history"], out["report"]) == ("none", [], [], None)
    assert (out["upstream"], out["downstream"]) == (["orders", "totals"], [])
    assert (await got(client, "/projects/shop/nodes/totals?env=work"))["place"] is None
    # Only datasets have details.
    for node in ("sum_up", "nope"):
        assert problem(await client.get(f"/projects/shop/nodes/{node}?env=work")) == (404, "not_found")


async def test_who_may_not_approve_sees_that_it_waits(make, db_session):
    run = await make.run()
    await make.approval(run, node="totals")
    viewer, operator = await make.member(run.project, "viewer"), await make.member(run.project, "operator")
    found = await inbox_read(db_session, await principal_of(db_session, viewer))
    assert [(item.kind, item.node, item.can_decide) for item in found] == [("approval", "totals", False)]
    assert (await inbox_read(db_session, await principal_of(db_session, operator)))[0].can_decide
    assert await inbox_read(db_session, await principal_of(db_session, await make.user())) == []


async def test_a_failure_in_prod_stays_until_a_run_succeeds(make, owner, db_session):
    project, moment = await make.project(), now()
    principal = await principal_of(db_session, owner)

    async def ended(status, hours):
        return await make.run(project, environment="prod", status=status, finished_at=moment - timedelta(hours=hours))

    failed = await ended("failed", 2)
    error = "checks failed: unique: kind; pointer not moved"
    await make.step(failed, node="sum_up", status="failed", error=error)
    await ended("cancelled", 1)
    found = await inbox_read(db_session, principal)
    assert [(item.kind, item.run, item.node, item.text) for item in found] == [
        ("check", failed.id, "sum_up", f"sum_up: {error}")
    ]
    await ended("succeeded", 0)
    assert await inbox_read(db_session, principal) == []


async def test_failures_in_prod_need_a_role_in_prod(make, db_session):
    failed = await make.run(environment="prod", status="failed", finished_at=now(), error="No plan")
    dev, prod = await make.member(failed.project, "viewer", "dev"), await make.member(failed.project, "viewer", "prod")
    assert await inbox_read(db_session, await principal_of(db_session, dev)) == []
    [item] = await inbox_read(db_session, await principal_of(db_session, prod))
    assert (item.run, item.kind, item.text) == (failed.id, "run", "No plan")


async def test_a_run_belongs_to_its_environment(make, db_session):
    run = await make.run(environment="prod")
    assert (await run_read(db_session, run.project, "prod", run.id)).id == run.id
    with pytest.raises(NotFoundError):
        await run_read(db_session, run.project, "work", run.id)


@pytest.mark.parametrize("approvals", [1, 5])
async def test_deciders_come_along(make, db_session, approvals):
    run = await make.run()
    for _ in range(approvals):
        await make.approval(run, status="approved", decided_by=await make.user(first_name="Pat"))
    with queries_counted() as queries:
        found = await run_read(db_session, run.project, "work", run.id)
    assert {approval.decider for approval in found.approvals} == {"Pat"}
    assert len(queries) == 4


async def test_the_detail_knows_the_usual_durations(make, db_session):
    earlier, moment = await make.run(), now()
    done = {"status": "built", "finished_at": moment}
    await make.step(earlier, node="sum_up", started_at=moment - timedelta(seconds=20), **done)
    run = await make.run(earlier.project)
    await make.step(run, node="sum_up")
    await make.step(run, node="export")
    assert (await run_read(db_session, run.project, "work", run.id)).usual_durations == {"sum_up": 20.0}


@pytest.fixture
async def listed(make, owner, client_of):
    project = await make.project(slug="shop")
    failed = await make.run(project, status="failed")
    nightly = await make.run(project, status="succeeded", trigger="nightly")
    await make.run(project, status="running", trigger="hourly")
    await make.run(project, environment="prod")
    await make.run()
    await make.step(failed, node="sum_up", outputs=["totals"], status="failed")
    await make.step(nightly, node="sum_up", outputs=["totals"], status="built")
    await make.step(nightly, node="export", outputs=["out"], status="reused")
    await make.step(nightly, node="orders", outputs=["orders"], status="inlined")
    return await client_of(owner)


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ("", ["running", "succeeded", "failed"]),
        ("status=&starter=&node=&trigger=", ["running", "succeeded", "failed"]),
        ("status=failed", ["failed"]),
        ("status=failed,running", ["running", "failed"]),
        ("starter=person", ["failed"]),
        ("starter=trigger", ["running", "succeeded"]),
        ("trigger=nightly", ["succeeded"]),
        ("node=sum_up", ["succeeded", "failed"]),
        ("node=out", ["succeeded"]),
        ("node=totals&starter=trigger", ["succeeded"]),
    ],
)
async def test_runs_of_an_environment_are_filtered(listed, filters, expected):
    runs = (await got(listed, f"{RUNS}&{filters}"))["results"]
    assert [run["status"] for run in runs] == expected
    # A filter does not change the counts.
    for run in runs:
        assert (run["node_count"], run["node_done"]) == {"nightly": (2, 2), "hourly": (0, 0), "": (1, 0)}[
            run["trigger"]
        ]


async def test_bad_filters_name_the_field(listed):
    assert problem(await listed.get(f"{RUNS}&starter=nobody")) == (400, "invalid")
    missing = await listed.get("/projects/shop/runs")
    assert missing.json()["errors"] == [{"code": "required", "detail": "This field is required.", "attr": "env"}]


async def test_pools_are_listed_also_when_they_cannot_be_asked(make, db_session, monkeypatch):
    pools = PoolService(db_session)
    await pools.setup()
    await pools.setup()
    await pools.define(PoolInput("highmem", "Big ones"))
    run = await make.run(status="running")
    await make.step(run, status="running", pool="highmem")
    await make.step(run, status="built", pool="highmem")

    async def pool_workers(pool):
        if pool == "highmem":
            raise ApplicationError("Offline", code="temporal_offline")
        return [{"identity": "w1", "seen_at": ""}]

    monkeypatch.setattr(temporal, "pool_workers", pool_workers)
    found = {pool.name: (pool.reachable, len(pool.workers), pool.running) for pool in await pools_read(db_session)}
    assert found == {"default": (True, 1, 0), "highmem": (False, 0, 1), "interactive": (True, 1, 0)}


async def test_a_pool_is_set_and_deleted(owner, client_of, db_session):
    client, pools = await client_of(owner), PoolService(db_session)
    await posted(client, "/pools/set", name="highmem")
    body = {"name": "highmem", "description": "Big ones"}
    assert await posted(client, "/pools/set", **body) == body
    bad = await client.post("/pools/set", json={"name": "High Mem"})
    assert (bad.status_code, bad.json()["errors"][0]["attr"]) == (400, "name")
    pool = await pools.get_one(description="Big ones")
    assert await posted(client, f"/pools/{pool.id}/delete") == {"deleted": True}
    await pools.setup()
    await db_session.commit()
    built_in = await pools.get_one(name="default")
    assert problem(await client.post(f"/pools/{built_in.id}/delete")) == (400, "built_in_pool")


async def test_the_system_counts_what_it_holds(make, owner, client_of, settings):
    settings.server.store = "s3://key:secret@bucket/store"
    await make.snapshot(size=10)
    await make.run()
    found = await got(await client_of(owner), "/instance/system")
    assert (found["snapshots"], found["bytes"], found["runs"], found["store"]) == (1, 10, 1, "bucket/store")
