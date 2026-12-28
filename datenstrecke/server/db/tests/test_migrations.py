import gzip
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from anyio.to_thread import run_sync
from sqlalchemy import select, text

from datenstrecke.server.db import models as m
from datenstrecke.server.db.config import config_make
from datenstrecke.server.settings import DatabaseSettings
from datenstrecke.server.tests.database import migrate

DJANGO = gzip.decompress(Path(__file__).with_name("django.sql.gz").read_bytes()).decode()
"""What `pg_dump --inserts` wrote about version 0.3, with one project that has runs, models and connections."""


@pytest.fixture
async def fresh(postgres, database):
    """An empty database of its own."""
    from datenstrecke.server import config

    name = f"migrated_{uuid4().hex}"
    async with config.alchemy.direct.connect() as connection:
        await connection.execute(text(f"CREATE DATABASE {name}"))
        found = config_make(DatabaseSettings(url=f"{postgres.rsplit('/', 1)[0]}/{name}"))
        yield found
        await found.engine.dispose()
        await connection.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))


async def differences(found):
    async with found.engine.connect() as connection:
        return await connection.run_sync(
            lambda sync: compare_metadata(MigrationContext.configure(sync, opts={"compare_type": True}), m.Run.metadata)
        )


async def load(found, script):
    async with found.direct.connect() as connection:
        raw = await connection.get_raw_connection()
        await raw.driver_connection.execute(script)


async def test_every_model_change_has_a_migration(fresh):
    await run_sync(migrate, fresh)
    assert await differences(fresh) == []


async def test_a_database_of_django_is_taken_over(fresh):
    await load(fresh, DJANGO)
    await run_sync(migrate, fresh)
    assert await differences(fresh) == []
    async with fresh.open() as session:
        [snapshot] = await session.scalars(text("SELECT id FROM runs_snapshot WHERE kind = 'table' LIMIT 1"))
        found = await session.get(m.Snapshot, snapshot)
        await session.refresh(found, ["manifest"])
        assert found.summary == m.summary_of(found.manifest)
        [admin] = await session.scalars(text("SELECT password FROM users_user WHERE email = 'admin@example.com'"))
        assert admin.startswith("pbkdf2_sha256$")
        [secrets] = await session.scalars(select(m.Binding.secrets).where(m.Binding.type == "s3"))
        assert secrets == {"secret_access_key": "very secret"}
        # A project takes everything along.
        await session.execute(text("DELETE FROM projects_project"))
        await session.commit()
        assert await session.scalar(text("SELECT count(*) FROM runs_run")) == 0


async def test_an_older_database_has_to_be_updated_first(fresh):
    await load(fresh, DJANGO)
    await load(fresh, "DELETE FROM django_migrations WHERE app = 'runs' AND name LIKE '0006%'")
    with pytest.raises(RuntimeError, match=r"Update to datenstrecke 0\.3 first"):
        await run_sync(migrate, fresh)
    async with fresh.open() as session:
        assert await session.scalar(text("SELECT count(*) FROM django_session")) is not None
