from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from advanced_alchemy.alembic.commands import AlembicCommands
from sqlalchemy import event, text

from datenstrecke.server import config
from datenstrecke.server.db.config import DatabaseConfig
from datenstrecke.server.db.session import Session


def migrate(database: DatabaseConfig) -> None:
    AlembicCommands(sqlalchemy_config=database).upgrade()


async def empty(session: Session) -> None:
    """Everything belongs to one of these rows, and goes with it. The preset roles stay."""
    for table in ("projects_project", "users_user", "auth_group", "access_auditentry", "runs_pool"):
        await session.execute(text(f"DELETE FROM {table}"))
    await session.execute(text("DELETE FROM access_role WHERE NOT preset"))
    await session.commit()


@contextmanager
def queries_counted() -> Iterator[list[str]]:
    """The queries that run inside of the block."""
    found: list[str] = []

    def note(connection: Any, cursor: Any, statement: str, *rest: Any) -> None:
        found.append(statement)

    engine = config.alchemy.engine.sync_engine
    event.listen(engine, "before_cursor_execute", note)
    try:
        yield found
    finally:
        event.remove(engine, "before_cursor_execute", note)
