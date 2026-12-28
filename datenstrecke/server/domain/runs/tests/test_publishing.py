from datetime import UTC, date, datetime
from uuid import UUID

import pytest
from sqlalchemy import delete, func, select

from datenstrecke.server.db import models as m
from datenstrecke.server.db.base import now
from datenstrecke.server.domain.projects.schemas import FileWrite
from datenstrecke.server.domain.projects.services.commits import commit_create
from datenstrecke.server.domain.runs import activities
from datenstrecke.server.integrations import repositories, temporal
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.tests.client import got, posted, problem, reason
from datenstrecke.server.tests.work import edit, hash_of

MERGES = "/projects/shop/merges"


@pytest.fixture
async def nightly(shop, owner, inline, client_of):
    """A trigger on `main`, which got there from a branch."""
    manifest = repositories.file_read("shop", "work", "datenstrecke.yaml")[0]
    trigger = '\ntriggers:\n  nightly:\n    cron: "0 5 * * *"\n    timezone: Europe/Berlin\n    build: [out]\n'
    base = hash_of(path="datenstrecke.yaml")
    files = [FileWrite("datenstrecke.yaml", manifest + trigger, base)]
    await commit_create(shop, branch="work", message="Schedule", files=files, actor=owner)
    return await posted(await client_of(owner), MERGES, branch="work", build=True)


async def test_publishing_checks_prod_and_syncs_triggers(nightly, inline, owner, client_of, db_session):
    run = await db_session.get(m.Run, nightly["run"])
    assert (run.environment, run.commit) == ("prod", nightly["commit"])
    assert list(inline.schedules) == ["trigger:shop:nightly"]
    client, address = await client_of(owner), "/projects/shop/triggers"
    assert await posted(client, f"{address}/nightly/pause", paused=True) == {"name": "nightly", "paused": True}
    assert inline.schedules["trigger:shop:nightly"]["paused"]
    listed = await got(client, address)
    assert (listed["online"], listed["triggers"][0]["paused"], listed["triggers"][0]["last_run"]) == (True, True, None)
    assert not (await posted(client, f"{address}/nightly/pause", paused=False))["paused"]
    assert await db_session.scalar(select(func.count()).select_from(m.TriggerState)) == 1
    assert problem(await client.post(f"{address}/nope/pause", json={"paused": True})) == (400, "unknown_trigger")


async def test_publishing_refuses_what_fails_in_prod(shop, owner, inline, client_of):
    client = await client_of(owner)
    assert problem(await client.post(MERGES, json={"branch": "work"})) == (400, "nothing_to_do")
    assert problem(await client.post(MERGES, json={"branch": "main"})) == (400, "unknown_ref")
    await edit(shop, owner, "SUM(amount)", "SUM(nope)")
    refused = await client.post(MERGES, json={"branch": "work"})
    assert problem(refused) == (400, "check_failed")
    assert reason(refused)[1].startswith("The check in prod failed. flows/main.yaml:22: ")


async def test_publishing_refuses_a_branch_whose_flow_tests_fail(shop, owner, inline, client_of, db_session):
    case = "sums:\n  transform: sum_up\n  inputs: {data: in.csv}\n  expect: {data: out.csv}\n"
    files = [
        FileWrite("tests/main.yaml", case),
        FileWrite("tests/in.csv", "id,kind,amount\n1,a,1.0\n2,a,2.0\n"),
        FileWrite("tests/out.csv", "kind,amount\na,4.0\n"),
    ]
    await commit_create(shop, branch="work", message="Test", files=files, actor=owner)
    before, client = repositories.commit_get("shop", "main"), await client_of(owner)
    refused = await client.post(MERGES, json={"branch": "work", "build": True})
    assert problem(refused) == (400, "tests_failed")
    assert reason(refused)[1].startswith("1 of 1 flow tests fail. sums: ")
    assert repositories.commit_get("shop", "main") == before
    assert await db_session.scalar(select(func.count()).select_from(m.Run)) == 0

    right = [FileWrite("tests/out.csv", "kind,amount\na,3.0\n", hash_of(path="tests/out.csv"))]
    await commit_create(shop, branch="work", message="Expect the sum", files=right, actor=owner)
    published = await posted(client, MERGES, branch="work")
    assert published == {"commit": repositories.commit_get("shop", "main").id, "run": None}


async def test_publishing_with_a_build_needs_the_scopes_of_a_build(shop, client_of, make):
    lead = await make.member(shop, "admin", "dev")
    await make.binding(lead, shop, "viewer", "prod")
    refused = await (await client_of(lead)).post(MERGES, json={"branch": "work", "build": True})
    assert reason(refused) == (403, "Missing scope flow:run")


async def test_a_trigger_with_nothing_to_do_records_no_run(nightly, inline, db_session):
    await db_session.execute(delete(m.Run))
    await db_session.commit()
    first = await activities.trigger_fire("shop", "nightly", now().isoformat())
    assert await inline(first) == "succeeded"
    second = await activities.trigger_fire("shop", "nightly", now().isoformat())
    assert await inline(second) == "nothing"
    rows = await db_session.execute(select(m.Run.id, m.User.label).join(m.User, m.User.id == m.Run.created_by_id))
    assert [(str(run), label) for run, label in rows] == [(first, "trigger")]


async def test_the_date_of_a_triggered_run_is_the_date_in_its_time_zone(nightly, db_session):
    # Half past midnight in Berlin is still the day before in UTC.
    run = await activities.trigger_fire("shop", "nightly", datetime(2026, 7, 1, 22, 30, tzinfo=UTC).isoformat())
    assert (await db_session.get(m.Run, UUID(run))).run_date == date(2026, 7, 2)


async def test_a_trigger_of_a_deleted_project_does_nothing(db_session):
    assert await activities.trigger_fire("gone", "nightly", now().isoformat()) is None


async def test_a_trigger_is_started_by_hand_as_the_caller(nightly, owner, client_of):
    client = await client_of(owner)
    started = await posted(client, "/projects/shop/triggers/nightly/run?env=prod")
    # It is a run of a person, so it counts as none of the trigger.
    assert (started["starter"], started["trigger"], started["targets"]) == ("Olga", "", ["out"])


async def test_triggers_are_listed_also_when_nobody_knows_their_schedule(nightly, owner, client_of, monkeypatch):
    async def offline(prefix):
        raise ApplicationError("Offline", code="temporal_offline")

    monkeypatch.setattr(temporal, "schedule_list", offline)
    listed = await got(await client_of(owner), "/projects/shop/triggers")
    assert (listed["online"], [item["name"] for item in listed["triggers"]]) == (False, ["nightly"])
