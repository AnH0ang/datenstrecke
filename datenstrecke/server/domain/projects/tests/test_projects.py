import pygit2
import pytest
from sqlalchemy import func, select

from datenstrecke.server.db import models as m
from datenstrecke.server.domain.flows.tasks import task_run
from datenstrecke.server.domain.projects.schemas import ProjectInput
from datenstrecke.server.domain.projects.services.branches import BranchService
from datenstrecke.server.domain.projects.services.projects import ProjectService
from datenstrecke.server.integrations import repositories
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.tests.client import got, posted, problem
from datenstrecke.server.tests.database import queries_counted
from datenstrecke.server.tests.work import build


@pytest.mark.parametrize("url", ["file:///etc", "/tmp/x", "http://host/x", "https://user:pw@host/x", "ssh://host/x"])
async def test_only_https_remotes(server, owner, db_session, url):
    with pytest.raises(ApplicationError, match="https address"):
        await ProjectService(db_session).make(ProjectInput(slug="other", remote_url=url), actor=owner)


@pytest.mark.parametrize("template", ["churn", "bikeshare"])
async def test_an_example_is_ready_to_build(server, owner, inline, db_session, template):
    project = await ProjectService(db_session).make(ProjectInput(slug="mine", template=template), actor=owner)
    await BranchService(db_session).make(project, "work")
    await db_session.commit()
    for environment in ("prod", "work"):
        # A worker reads the schema of every source, so this goes through each connection and the uploads.
        found = await task_run(db_session, project, environment, "inspect")
        assert found["diagnostics"] == []
        assert "build" in {step["action"] for step in found["steps"].values()}


async def test_a_project_is_made_changed_and_deleted(server, owner, client_of, db_session):
    client = await client_of(owner)
    assert (await posted(client, "/projects/create", slug="new", description="Mine"))["description"] == "Mine"
    assert problem(await client.post("/projects/create", json={"slug": "new"})) == (400, "unique")
    changed = await posted(client, "/projects/new/update", keep_days=30, remote_url="")
    assert (changed["keep_days"], changed["keep_snapshots"]) == (30, 5)
    wrong = await client.post("/projects/new/delete", json={"confirm": "wrong"})
    assert wrong.json()["errors"][0]["attr"] == "confirm"
    assert await posted(client, "/projects/new/delete", confirm="new") == {"deleted": True}
    assert await db_session.scalar(select(func.count()).select_from(m.Project)) == 0


@pytest.mark.parametrize("body", [{"keep_days": -1}, {"keep_snapshots": 0}, {"remote_url": "file:///etc"}])
async def test_bad_settings_are_refused(owner, client_of, make, body):
    await make.project(slug="shop")
    assert (await (await client_of(owner)).post("/projects/shop/update", json=body)).status_code == 400


async def test_a_project_that_fails_leaves_nothing_behind(server, owner, client_of, monkeypatch, db_session):
    def broken(*args):
        raise ApplicationError("The disk is full")

    monkeypatch.setattr(repositories, "commit_write", broken)
    client = await client_of(owner)
    assert problem(await client.post("/projects/create", json={"slug": "new"})) == (400, "invalid")
    assert not repositories.repository_path("new").exists()
    assert await db_session.scalar(select(func.count()).select_from(m.Project)) == 0


async def test_a_project_takes_its_runs_and_snapshots_along(shop, owner, inline, db_session):
    await build(db_session, shop, owner, inline)
    await ProjectService(db_session).remove(shop)
    assert repositories.repository_path("shop").exists()
    await db_session.commit()
    for model in (m.Project, m.Snapshot, m.Pointer, m.Run, m.NodeExecution, m.CheckResult, m.RoleBinding):
        rows = select(func.count()).select_from(model)
        # The role of the owner is one of the instance.
        assert await db_session.scalar(rows) == (1 if model is m.RoleBinding else 0)
    assert await db_session.scalar(select(func.count()).select_from(m.User)) == 1
    assert not repositories.repository_path("shop").exists()


async def test_projects_are_listed_with_their_health(shop, owner, client_of, make):
    client = await client_of(owner)
    [row] = (await got(client, "/projects"))["projects"]
    assert (row["slug"], row["health"]) == ("shop", {"last_run": None, "failing_checks": 0, "waiting": 0})
    run = await make.run(shop, environment="prod", status="failed")
    await make.check(run, status="failed")
    await make.check(run, status="failed", severity="warn")
    await make.approval(run)
    [row] = (await got(client, "/projects"))["projects"]
    assert (row["health"]["last_run"]["id"], row["health"]["failing_checks"], row["health"]["waiting"]) == (
        str(run.id),
        1,
        1,
    )
    assert await got(client, "/projects/shop/health?env=prod") == row["health"]
    assert (await got(client, "/projects/shop/health?env=work"))["last_run"] is None


async def test_more_projects_need_no_more_queries(owner, client_of, make):
    client = await client_of(owner)
    counts = []
    for _ in range(2):
        for _ in range(3):
            await make.run(await make.project(), environment="prod")
        with queries_counted() as queries:
            await got(client, "/projects")
        counts.append(len(queries))
    assert counts == [3, 3]


async def test_an_unknown_project_is_not_found(owner, client_of):
    assert problem(await (await client_of(owner)).get("/projects/nope/files")) == (404, "not_found")


async def test_a_failure_of_the_git_host_is_shown_and_cleared(shop, owner, client_of, db_session, monkeypatch):
    shop.remote_url, shop.remote_token = "https://git.example.com/shop", "hush"
    await db_session.commit()
    given = []

    def refuse(*args):
        given.append(args)
        raise pygit2.GitError("no route to the host")

    client = await client_of(owner)
    monkeypatch.setattr(repositories, "repository_push", refuse)
    failed = await posted(client, "/projects/shop/sync")
    assert (failed["remote_error"], failed["remote_synced_at"]) == ("no route to the host", None)
    assert given == [("shop", "https://git.example.com/shop", "hush")]
    monkeypatch.setattr(repositories, "repository_push", lambda *args: None)
    done = await posted(client, "/projects/shop/sync")
    assert (done["remote_error"], done["remote_synced_at"] is None) == ("", False)
    assert "hush" not in str(done)
