"""How the server talks to Postgres."""

from collections.abc import Callable
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any

import msgspec
from advanced_alchemy.extensions.litestar import AlembicAsyncConfig, EngineConfig, SQLAlchemyAsyncConfig
from litestar.datastructures import State
from litestar.types import Message, Scope
from sqlalchemy import event
from sqlalchemy.exc import DisconnectionError
from sqlalchemy.ext.asyncio import AsyncEngine

from datenstrecke.server.db.session import Session
from datenstrecke.server.settings import DatabaseSettings

SAFE = ("GET", "HEAD", "OPTIONS")
"""The methods that change nothing."""
HELD = "db_session"
MIGRATIONS = Path(__file__).parent / "migrations"


@dataclass(eq=False)
class DatabaseConfig(SQLAlchemyAsyncConfig):
    """The one pool of a process, and the sessions on it."""

    @cached_property
    def engine(self) -> AsyncEngine:
        engine = self.get_engine()
        event.listen(engine.sync_engine, "checkout", connection_check)
        return engine

    @cached_property
    def direct(self) -> AsyncEngine:
        """The same pool without transactions.

        A request that only reads then costs its queries, and not BEGIN and ROLLBACK around them.
        """
        return self.engine.execution_options(isolation_level="AUTOCOMMIT")

    def open(self, *, direct: bool = False) -> Session:
        return Session(bind=self.direct if direct else self.engine, expire_on_commit=False)

    def create_session_maker(self) -> Callable[[], Session]:
        return self.open

    def provide_session(self, state: State, scope: Scope) -> Session:
        """One session for each request. A GET reads without a transaction, unless its handler says `writes=True`."""
        held = scope["state"]
        if HELD not in held:
            reads = scope["type"] == "http" and scope.get("method") in SAFE
            held[HELD] = self.open(direct=reads and not scope["route_handler"].opt.get("writes"))
        return held[HELD]


async def session_close(message: Message, scope: Scope) -> None:
    """Give the connection back before the answer is sent. What nobody has committed is undone."""
    if message["type"] == "http.response.start" and (session := scope["state"].pop(HELD, None)):
        await session.close()


def connection_check(connection: Any, record: Any, proxy: Any) -> None:
    """Postgres was restarted, and this connection has ended. The pool then opens another one.

    asyncpg notices that by itself, so nothing has to be asked over the network.
    """
    if connection.driver_connection.is_closed():
        raise DisconnectionError


def config_make(settings: DatabaseSettings) -> DatabaseConfig:
    scheme, _, address = settings.url.partition("://")
    return DatabaseConfig(
        connection_string=f"postgresql+asyncpg://{address}" if scheme in ("postgres", "postgresql") else settings.url,
        before_send_handler=session_close,
        engine_config=EngineConfig(
            pool_size=settings.pool_size,
            max_overflow=0,
            pool_timeout=10,
            pool_use_lifo=True,
            json_serializer=lambda value: msgspec.json.encode(value).decode(),
            json_deserializer=msgspec.json.decode,
        ),
        alembic_config=AlembicAsyncConfig(
            script_config=str(MIGRATIONS / "alembic.ini"),
            script_location=str(MIGRATIONS),
            version_table_name="alembic_version",
        ),
    )
