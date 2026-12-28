import pytest
from sqlalchemy import text

from datenstrecke.server import config
from datenstrecke.server.db import models as m
from datenstrecke.server.lib.crypt import cipher


async def test_work_waits_for_the_commit(db_session, make):
    done = []

    async def work():
        done.append(True)

    db_session.after_commit(work)
    await db_session.rollback()
    await db_session.commit()
    assert done == []
    db_session.after_commit(work)
    assert done == []
    await db_session.commit()
    await db_session.commit()
    assert done == [True]


async def test_an_error_of_the_work_leaves_the_changes(db_session):
    async def work():
        raise OSError("no route")

    db_session.add(m.Pool(name="highmem"))
    db_session.after_commit(work)
    with pytest.raises(OSError, match="no route"):
        await db_session.commit()
    async with config.alchemy.open(direct=True) as other:
        assert await other.scalar(text("SELECT count(*) FROM runs_pool")) == 1


async def test_a_change_moves_the_time_of_the_change(db_session, make):
    project = await make.project()
    before = project.updated_at
    await db_session.commit()
    assert project.updated_at == before
    project.description = "new"
    await db_session.commit()
    assert project.updated_at > before


async def test_secrets_cannot_be_read_in_the_database(db_session, make):
    project = await make.project(remote_token="hush")
    connection = m.Connection(project_id=project.id, name="lake", bindings=[])
    secrets = {"key": "hush", "headers": {"a": "b"}}
    connection.bindings.append(m.Binding(kind="prod", type="s3", config={}, secrets=secrets))
    await make.row(connection)
    stored = (await db_session.execute(text("SELECT secrets FROM connections_binding"))).scalar_one()
    assert "hush" not in str(stored)
    assert cipher().decrypt(stored["key"].encode() if isinstance(stored, dict) else b"") == b"hush"
    token = (await db_session.execute(text("SELECT remote_token FROM projects_project"))).scalar_one()
    assert "hush" not in token
    async with config.alchemy.open() as other:
        assert (await other.get(m.Binding, connection.bindings[0].id)).secrets == secrets


async def test_a_connection_that_has_ended_is_replaced(db_session):
    """Postgres was restarted. The next request must not fail because of it."""
    for direct in (False, True):
        async with config.alchemy.open(direct=direct) as session:
            await session.execute(text("SELECT 1"))
    await db_session.execute(
        text(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity"
            " WHERE pid <> pg_backend_pid() AND datname = current_database()"
        )
    )
    await db_session.commit()
    from asyncio import sleep

    await sleep(0.05)
    async with config.alchemy.open() as one, config.alchemy.open() as other:
        assert await one.scalar(text("SELECT 1")) == await other.scalar(text("SELECT 1")) == 1
