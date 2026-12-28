import pytest
from sqlalchemy import func, select

from datenstrecke.server.db import models as m
from datenstrecke.server.domain.runs import activities
from datenstrecke.server.domain.runs.schemas import ApprovalInput
from datenstrecke.server.domain.runs.services.approvals import ApprovalService
from datenstrecke.server.domain.runs.services.runs import RunService
from datenstrecke.server.integrations import temporal
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.tests.client import got, posted, problem
from datenstrecke.server.tests.work import build, edit, steps_of


@pytest.fixture
async def waiting(shop, owner, inline, db_session):
    """A run whose new snapshot waits for a person."""
    await edit(shop, owner, "- unique: [kind]", "- unique: [kind]\n      - approval: work")
    run = await RunService(db_session).ask(shop, "work", actor=owner)
    await db_session.commit()
    assert await inline(run.id) == "waiting"
    return run


async def pointer(session):
    return await session.scalar(
        select(m.Pointer).where(m.Pointer.node == "totals").execution_options(populate_existing=True)
    )


async def test_an_approval_holds_the_pointer(shop, owner, waiting, inline, client_of, db_session):
    run, client = str(waiting.id), await client_of(owner)
    assert (await steps_of(db_session, waiting))["sum_up"].status == "waiting"
    assert await pointer(db_session) is None
    [item] = (await got(client, "/inbox"))["items"]
    assert (item["kind"], item["node"], item["can_decide"]) == ("approval", "totals", True)
    address = f"/projects/shop/runs/{run}/approvals/totals?env=work"
    assert await posted(client, address, approve=True, comment="fine") == {"node": "totals", "status": "approved"}
    # The workflow takes the decision and runs the step once more, which publishes the snapshot it finds.
    assert await activities.approval_apply(run, "sum_up") == "approved"
    assert await activities.node_execute(run, "sum_up") == "good"
    assert (await steps_of(db_session, waiting))["sum_up"].status == "built"
    assert (await pointer(db_session)).moved_by_id == owner.id
    assert await activities.node_execute(run, "export") == "good"
    assert await activities.run_finish(run, False) == "succeeded"
    detail = await got(client, f"/projects/shop/runs/{run}?env=work")
    [approval] = detail["approvals"]
    assert (approval["status"], approval["decided_by"], approval["comment"]) == ("approved", "Olga", "fine")
    assert {check["detail"] for check in detail["checks"] if check["type"] == "approval"} == {"approved by Olga"}
    # The decision stays with the snapshot, so nobody is asked twice.
    assert (await build(db_session, shop, owner, inline)).status == "succeeded"
    assert await db_session.scalar(select(func.count()).select_from(m.Approval)) == 1


async def test_a_rejection_fails_the_step(owner, waiting, client_of, db_session):
    run, client = str(waiting.id), await client_of(owner)
    address = f"/projects/shop/runs/{run}/approvals/totals?env=work"
    await posted(client, address, approve=False, comment="too few rows")
    assert await activities.approval_apply(run, "sum_up") == "failed"
    step = (await steps_of(db_session, waiting))["sum_up"]
    assert (step.status, step.error) == ("failed", "totals rejected by Olga: too few rows")
    assert await pointer(db_session) is None
    assert problem(await client.post(address, json={"approve": True})) == (400, "not_waiting")


async def test_a_run_that_has_ended_takes_no_decision(owner, waiting, db_session, monkeypatch):
    async def ended(*args):
        raise ApplicationError("The run has already ended", code="run_ended")

    monkeypatch.setattr(temporal, "workflow_signal", ended)
    with pytest.raises(ApplicationError, match="already ended"):
        await ApprovalService(db_session).decide(waiting, "totals", ApprovalInput(True), actor=owner)
    assert await db_session.scalar(select(m.Approval.status)) == "expired"
