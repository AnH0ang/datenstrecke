"""Runs the migrations. Advanced Alchemy calls it for `datenstrecke-server database …`."""

import asyncio
from typing import Any

from alembic import context
from sqlalchemy import Connection, pool
from sqlalchemy.ext.asyncio import create_async_engine

from datenstrecke.server.db import models as m

config: Any = context.config


def run(connection: Connection) -> None:
    # One transaction for all of them, so a migration that fails leaves the database as it was.
    context.configure(connection=connection, target_metadata=m.Run.metadata, version_table=config.version_table_name)
    with context.begin_transaction():
        context.run_migrations()


async def connect() -> None:
    engine = create_async_engine(config.db_url, poolclass=pool.NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(run)
    await engine.dispose()


asyncio.run(connect())
