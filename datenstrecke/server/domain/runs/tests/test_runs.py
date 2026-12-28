import asyncio
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from datenstrecke.server.db import models as m
from datenstrecke.server.db.base import now
from datenstrecke.server.domain.connections.schemas import ChannelInput
from datenstrecke.server.domain.connections.services.channels import ChannelService
from datenstrecke.server.domain.runs import activities
from datenstrecke.server.domain.runs.services import pointers as pointers_module
from datenstrecke.server.domain.runs.services import runs as runs_module
from datenstrecke.server.domain.runs.services import steps as steps_module
from datenstrecke.server.domain.runs.services.notifications import run_notify
from datenstrecke.server.domain.runs.services.pointers import PointerService
from datenstrecke.server.domain.runs.services.runs import RunService
from datenstrecke.server.domain.runs.services.snapshots import SnapshotService
from datenstrecke.server.domain.runs.services.steps import fingerprint_lock
from datenstrecke.server.integrations import repositories, temporal
from datenstrecke.server.integrations.runtime import InfrastructureError
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.tests.client import posted, problem
from datenstrecke.server.tests.work import build, edit, statuses, steps_of


async def test_a_run_that_cannot_start_has_failed(shop, owner, client_of, monkeypatch, db_session):
    async def offline(*args, **options):
        raise ApplicationError("The workflow service cannot be reached", code="temporal_offline")

    monkeypatch.setattr(temporal, "workflow_start", offline)
    refused = await (await client_of(owner)).post("/projects/shop/build?env=work", json={})
    assert problem(refused) == (400, "temporal_offline")
    run = (await db_session.scalars(select(m.Run))).one()
    assert (run.status, run.error) == ("failed", "The workflow service cannot be reached")


async def test_unknown_targets_and_parameters_are_refused(shop, owner, db_session):
    with pytest.raises(ApplicationError, match="No dataset, transform or flow nope"):
        await RunService(db_session).ask(shop, "work", actor=owner, targets=["nope"])


async def test_only_an_active_run_can_be_cancelled(make, owner, client_of, monkeypatch):
    cancelled = []

    async def workflow_cancel(id):
        cancelled.append(id)

    monkeypatch.setattr(temporal, "workflow_cancel", workflow_cancel)
    project, client = await make.project(slug="shop"), await client_of(owner)
    run, done = await make.run(project, status="running"), await make.run(project, status="succeeded")
    assert (await posted(client, f"/projects/shop/runs/{run.id}/cancel?env=work"))["id"] == str(run.id)
    assert cancelled == [str(run.id)]
    refused = await client.post(f"/projects/shop/runs/{done.id}/cancel?env=work")
    assert problem(refused) == (400, "run_ended")


async def test_a_cancelled_run_leaves_nothing_open(make, db_session):
    run = await make.run(status="running")
    done, left = await make.step(run, status="built"), await make.step(run, status="waiting")
    approval = await make.approval(run)
    assert await activities.run_finish(str(run.id), True) == "cancelled"
    for row in (run, done, left, approval):
        await db_session.refresh(row)
    assert (done.status, left.status, left.error) == ("built", "skipped", "the run was cancelled")
    assert (approval.status, run.finished_at is not None) == ("expired", True)


async def test_what_reads_a_failed_step_is_skipped(make, db_session):
    run = await make.run(status="running")
    failed = await make.step(run, status="running")
    current = await make.step(run, status="reused", needs=[failed.node])
    after = await make.step(run, status="reused", needs=[current.node])
    other = await make.step(run, status="reused")
    await activities.node_fail(str(run.id), failed.node, "out of memory")
    assert await activities.run_finish(str(run.id), False) == "failed"
    assert await statuses(db_session, run) == {
        failed.node: "failed",
        current.node: "skipped",
        after.node: "skipped",
        other.node: "reused",
    }


async def test_a_run_finishes_once(make):
    run = await make.run(status="succeeded", finished_at=now())
    assert await activities.run_finish(str(run.id), True) == "succeeded"
    assert await activities.run_finish(str(uuid4()), False) == "nothing"


async def test_only_what_is_no_fault_of_the_project_is_tried_again(
    shop, owner, inline, db_session, monkeypatch, settings
):
    run = await RunService(db_session).ask(shop, "work", actor=owner)
    await db_session.commit()
    await activities.run_plan(str(run.id))
    run_task = steps_module.run_task

    async def broken(*args, **values):
        raise InfrastructureError("The disk is full")

    with monkeypatch.context() as broken_once:
        broken_once.setattr(steps_module, "run_task", broken)
        with pytest.raises(InfrastructureError):
            await activities.node_execute(str(run.id), "sum_up")
    assert steps_module.run_task is run_task
    assert await activities.node_execute(str(run.id), "sum_up") == "good"
    assert (await steps_of(db_session, run))["sum_up"].attempts == 2


async def test_two_runs_do_not_compute_the_same(make):
    """The second one waits until the first has what both of them need."""
    project, order = await make.project(), []

    async def hold(name):
        async with fingerprint_lock(project, "sum_up", "f1"):
            order.append(f"{name} in")
            await asyncio.sleep(0.05)
            order.append(f"{name} out")

    await asyncio.wait_for(asyncio.gather(hold("a"), hold("b")), 5)
    assert [entry.split()[1] for entry in order] == ["in", "out", "in", "out"]


async def test_a_pointer_moves_and_is_audited_once(make, db_session):
    project, actor, pointers = await make.project(), await make.user(), PointerService(db_session)
    first, second = await make.snapshot(project), await make.snapshot(project)
    for snapshot in (first, second, second):
        await pointers.move(project, "work", snapshot, actor)
        await db_session.commit()
        db_session.expunge_all()
    assert await pointers.fingerprints(project, "work") == {"totals": second.fingerprint}
    moves = select(func.count()).select_from(m.AuditEntry).where(m.AuditEntry.operation == "pointer_move")
    assert await db_session.scalar(moves) == 2


async def test_the_alias_of_a_model_follows_after_the_commit(make, db_session, monkeypatch):
    moved = []
    monkeypatch.setattr(pointers_module, "model_alias_set", lambda **values: moved.append(values))
    project = await make.project(slug="shop")
    model = await make.model(project)
    await PointerService(db_session).move(project, "prod", model, await make.user())
    assert moved == []
    await db_session.commit()
    assert moved == [{"project": "shop", "node": "churn_model", "environment": "prod", "version": "3"}]


async def test_a_new_environment_starts_where_its_origin_is(make, db_session):
    project = await make.project()
    snapshot = await make.snapshot(project)
    await make.pointer(snapshot, "prod")
    await PointerService(db_session).copy(project, source="main", target="work")
    copy = await PointerService(db_session).get_one(environment="work")
    assert (copy.snapshot_id, copy.node, copy.created_at is not None) == (snapshot.id, "totals", True)


async def test_retention_keeps_what_is_used(shop, owner, inline, db_session):
    shop.keep_snapshots, shop.keep_days = 1, 7
    await build(db_session, shop, owner, inline)
    for old, new in (("SUM", "MAX"), ("MAX", "MIN"), ("MIN", "AVG")):
        await edit(shop, owner, f"{old}(amount)", f"{new}(amount)")
        await build(db_session, shop, owner, inline)
    snapshots = SnapshotService(db_session)
    assert await snapshots.collect(shop) == 0
    assert await snapshots.collect(shop, now() + timedelta(days=8)) == 6
    await db_session.commit()
    totals = select(func.count()).select_from(m.Snapshot).where(m.Snapshot.node == "totals")
    assert await db_session.scalar(totals) == 1
    again = await build(db_session, shop, owner, inline)
    assert set((await statuses(db_session, again)).values()) == {"inlined", "reused"}
    assert await activities.snapshots_collect() == 0


async def test_retention_keeps_what_a_model_was_trained_on(make, db_session):
    project = await make.project(keep_snapshots=0, keep_days=0)
    model = await make.model(project, built_at=now() - timedelta(days=2))
    await make.pointer(model)
    trained = await make.snapshot(project, node="train", fingerprint="f0", built_at=now() - timedelta(days=2))
    active = await make.snapshot(project, node="busy", fingerprint="f9", built_at=now() - timedelta(days=2))
    await make.step(await make.run(project, status="running"), outputs=["busy"], fingerprint="f9")
    gone = await make.snapshot(project, built_at=now() - timedelta(days=2))
    assert await SnapshotService(db_session).collect(project) == 1
    left = set(await db_session.scalars(select(m.Snapshot.id)))
    assert left == {model.id, trained.id, active.id}
    assert gone.id not in left


@pytest.fixture
async def sent(shop, db_session, monkeypatch):
    """What goes out for a project whose manifest asks for failed runs."""
    manifest = repositories.file_read("shop", "main", "datenstrecke.yaml")[0]
    text = f"{manifest}\nnotify:\n  when: [run_failed, check_warned, approval_waiting]\n  to: [team]\n"
    repositories.commit_write("shop", "main", {"datenstrecke.yaml": text}, "Notify", "Olga", "")
    for name in ("team", "other"):
        await ChannelService(db_session).define(shop, name, ChannelInput("email", target=f"{name}@example.com"))
    await db_session.commit()
    messages = []

    async def send(self, channel, **values):
        messages.append((channel.name, values["title"], values["text"]))

    monkeypatch.setattr(ChannelService, "send", send)
    return messages


async def test_the_manifest_says_who_hears_what(shop, make, sent, db_session):
    commit = repositories.commit_get("shop", "main").id
    run = await make.run(shop, environment="prod", commit=commit, status="failed")
    await make.step(run, node="sum_up", status="failed", error="no column kind")
    await run_notify(db_session, run, "run_failed")
    [(channel, title, text)] = sent
    assert (channel, title) == ("team", "shop: a run failed in prod")
    assert "sum_up: no column kind" in text
    await run_notify(db_session, run, "run_succeeded")
    assert len(sent) == 1


@pytest.fixture
async def ending(shop, make, sent):
    """A run in `prod` that is about to end."""
    commit = repositories.commit_get("shop", "main").id
    return await make.run(shop, environment="prod", commit=commit, status="running")


async def test_a_check_that_only_warns_is_reported(ending, make, sent):
    values = {"node": "scores", "label": "drift against model", "detail": "0.31 is above 0.2", "severity": "warn"}
    await make.check(ending, status="failed", **values)
    await make.check(ending, status="passed", severity="warn")
    assert await activities.run_finish(str(ending.id), False) == "succeeded"
    [(_, title, text)] = sent
    assert title == "shop: a check warns in prod"
    assert "scores: drift against model: 0.31 is above 0.2" in text


async def test_a_mistake_that_stops_the_planning_is_reported(ending, sent, db_session, monkeypatch):
    async def refuse(*args, **values):
        raise ApplicationError("The project has no uv.lock", code="no_lock")

    monkeypatch.setattr(runs_module, "run_task", refuse)
    assert await activities.run_plan(str(ending.id)) == []
    assert await activities.run_finish(str(ending.id), False) == "failed"
    await db_session.refresh(ending)
    assert (ending.error, ending.finished_at is not None) == ("The project has no uv.lock", True)
    [(_, title, text)] = sent
    assert title == "shop: a run failed in prod"
    assert "The project has no uv.lock" in text


async def test_branches_are_quiet(shop, make, sent, db_session):
    run = await make.run(shop, commit=repositories.commit_get("shop", "main").id, status="failed")
    await run_notify(db_session, run, "run_failed")
    assert sent == []
