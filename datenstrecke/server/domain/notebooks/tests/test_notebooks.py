import pytest
from sqlalchemy import select

from datenstrecke.server.db import models as m
from datenstrecke.server.domain.notebooks.schemas import NotebookInput
from datenstrecke.server.domain.notebooks.service import NotebookSessionService, notebook_create
from datenstrecke.server.domain.notebooks.serving import notebook_keep
from datenstrecke.server.integrations import repositories, temporal
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.tests.client import got, posted
from datenstrecke.server.tests.work import save

PATH = "notebooks/explore.py"
NOTEBOOKS = "/projects/shop/notebooks"


async def test_notebooks_are_listed_with_running_sessions(shop, owner, make, client_of):
    client = await client_of(owner)
    assert await posted(client, f"{NOTEBOOKS}/create", branch="work", name="explore") == {"path": PATH}
    session = await make.notebook(shop, owner)
    await make.notebook(shop, owner, status="stopped")
    found = await got(client, f"{NOTEBOOKS}?env=work")
    assert [item["path"] for item in found["notebooks"]] == [PATH]
    assert [(item["id"], item["owner"]) for item in found["sessions"]] == [(str(session.id), "Olga")]
    assert (await got(client, f"{NOTEBOOKS}?env=prod"))["notebooks"] == []


async def test_a_notebook_is_a_file_of_the_branch(shop, owner):
    values = NotebookInput("work", "explore", "totals")
    assert await notebook_create(shop, values, actor=owner) == PATH
    text, _ = repositories.file_read("shop", "work", PATH)
    assert 'ds.dataset("totals").collect()' in text
    compile(text, PATH, "exec")
    with pytest.raises(ApplicationError, match="newer version"):
        await notebook_create(shop, values, actor=owner)


async def test_a_session_belongs_to_its_owner(shop, owner, make, client_of):
    client, session = await client_of(owner), await make.notebook(shop)
    assert (await client.get(f"{NOTEBOOKS}/sessions/{session.id}?env=work")).status_code == 404
    mine = await make.notebook(shop, owner)
    assert (await got(client, f"{NOTEBOOKS}/sessions/{mine.id}?env=work"))["status"] == "starting"


async def test_the_gate_names_the_worker(owner, make, client_of):
    session = await make.notebook(owner=owner, address="worker:2718", status="running")
    uri = {"X-Forwarded-Uri": session.url}
    opened = await (await client_of(owner)).get("/gates/notebook", headers=uri)
    assert (opened.json(), opened.headers["X-Upstream"]) == ({"allowed": True}, "worker:2718")
    assert (await (await client_of(await make.user())).get("/gates/notebook", headers=uri)).status_code == 403


async def test_only_the_owner_reaches_a_running_session(make, db_session):
    owner, sessions = await make.user(), NotebookSessionService(db_session)
    session = await make.notebook(owner=owner, address="worker:2718", status="running")
    for rest in ("", "/", "/api/status", "?file=x"):
        assert await sessions.behind(f"/notebooks/{session.id}{rest}", owner) is session
    assert await sessions.behind(session.url, await make.user()) is None
    assert await sessions.behind(f"/notebooks/{session.id}x", owner) is None
    for other in (
        await make.notebook(owner=owner),
        await make.notebook(owner=owner, address="worker:2718", status="stopped"),
    ):
        assert await sessions.behind(other.url, owner) is None


@pytest.fixture
async def started(monkeypatch):
    """The workflows that would have been started."""
    calls = []

    async def workflow_start(name, *args, **options):
        calls.append(options["id"])

    monkeypatch.setattr(temporal, "workflow_start", workflow_start)
    return calls


@pytest.fixture
async def start(shop, owner, client_of, started):
    await notebook_create(shop, NotebookInput("work", "explore", ""), actor=owner)
    client = await client_of(owner)

    async def call():
        return await client.post(f"{NOTEBOOKS}/sessions?env=work", json={"path": PATH})

    return call


async def test_a_person_has_one_session_per_notebook(start, started):
    first, second = await start(), await start()
    assert first.json()["id"] == second.json()["id"]
    assert started == [f"notebook:{first.json()['id']}"]


async def test_a_session_that_cannot_start_does_not_block_the_next(start, monkeypatch, db_session):
    async def offline(*args, **options):
        raise ApplicationError("The workflow service cannot be reached", code="temporal_offline")

    with monkeypatch.context() as broken:
        broken.setattr(temporal, "workflow_start", offline)
        assert (await start()).status_code == 400
    failed = await db_session.scalar(select(m.NotebookSession))
    assert (failed.status, failed.error) == ("failed", "The workflow service cannot be reached")
    assert failed.ended_at is not None
    session = (await start()).json()
    assert (session["id"] != str(failed.id), session["status"]) == (True, "starting")


async def test_only_a_running_session_can_be_stopped(shop, owner, make, client_of, monkeypatch):
    cancelled = []

    async def workflow_cancel(id):
        cancelled.append(id)

    monkeypatch.setattr(temporal, "workflow_cancel", workflow_cancel)
    client, session = await client_of(owner), await make.notebook(shop, owner, status="running")
    await posted(client, f"{NOTEBOOKS}/sessions/{session.id}/stop?env=work")
    assert cancelled == [f"notebook:{session.id}"]
    ended = await make.notebook(shop, owner, status="stopped")
    refused = await client.post(f"{NOTEBOOKS}/sessions/{ended.id}/stop?env=work")
    assert "already stopped" in refused.text


@pytest.fixture
async def edited(shop, owner, make, tmp_path, db_session):
    """End a session in which somebody added a line to a notebook."""
    await notebook_create(shop, NotebookInput("work", "explore", ""), actor=owner)
    commit = repositories.commit_get("shop", "work").id
    text = repositories.file_read("shop", "work", PATH)[0]
    file = tmp_path / "session" / PATH
    file.parent.mkdir(parents=True)

    async def end(user=owner, environment="work", line="# mine\n", meanwhile=None):
        file.write_text(text + line)
        if meanwhile:
            await save(shop, owner, text + meanwhile, path=PATH)
        session = await make.notebook(shop, user, environment=environment, status="running")
        await notebook_keep(db_session, session, tmp_path / "session", commit)
        return session

    return end


async def test_changes_are_committed_when_a_session_ends(edited):
    session = await edited()
    assert (session.status, session.error) == ("stopped", "")
    assert session.commit == repositories.commit_get("shop", "work").id
    assert repositories.file_read("shop", "work", PATH)[0].endswith("# mine\n")


async def test_a_session_without_changes_makes_no_commit(edited):
    before = repositories.commit_get("shop", "work").id
    session = await edited(line="")
    assert (session.status, session.commit, session.error) == ("stopped", "", "")
    assert repositories.commit_get("shop", "work").id == before


async def test_a_conflict_goes_to_a_file_of_its_own(edited):
    session = await edited(meanwhile="# theirs\n")
    assert repositories.file_read("shop", "work", PATH)[0].endswith("# theirs\n")
    copy = f"notebooks/explore_{str(session.id)[-6:]}.py"
    assert repositories.file_read("shop", "work", copy)[0].endswith("# mine\n")


async def test_who_may_not_write_code_saves_nothing(shop, edited, make):
    assert (await edited(user=await make.member(shop, "viewer"))).error == "The changes were not saved"
    assert (await edited(environment="prod")).error == "The changes were not saved"
