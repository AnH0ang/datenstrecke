from collections.abc import Generator
from contextlib import contextmanager
from typing import Any, ClassVar, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.connections.databases import BaseDatabaseConnection
from datenstrecke.engine.connections.merging import STAGE, merge_statements
from datenstrecke.engine.connections.place import Place
from datenstrecke.engine.errors import DefinitionError


@contextmanager
def driver() -> Generator[None]:
    """Polars names the missing package for `pip`, but the environment of a project comes from its lockfile."""
    try:
        yield
    except ModuleNotFoundError as error:
        advice = (
            "Add the driver to the dependencies of the project, or lock them again if it was made before this version"
        )
        raise DefinitionError(f"{error}. {advice}", field="connection") from error


class Database(BaseDatabaseConnection):
    """PostgreSQL, SQLite, or any other database that Polars has a driver for."""

    secrets: ClassVar[tuple[str, ...]] = ("password",)
    type: Literal["database"] = "database"
    url: str = Field(description="Such as postgresql://user@host:5432/name, without the password")
    password: str = ""

    def address(self) -> str:
        if not self.password:
            return self.url
        from sqlalchemy import make_url

        return make_url(self.url).set(password=self.password).render_as_string(hide_password=False)

    def adbc(self) -> Any:
        """These come with their driver. It reports a wrong password at once, where the usual one keeps trying."""
        return "adbc" if self.url.split(":")[0] in ("postgresql", "postgres", "sqlite") else None

    def identity(self) -> str:
        return self.url

    def source(self) -> dict[str, Any]:
        return {"connection": self.address(), "driver": self.adbc()}

    def scan(self, place: Place) -> pl.LazyFrame:
        with driver():
            return super().scan(place)

    def write(self, frame: pl.DataFrame, table: str, mode: Any) -> None:
        with driver():
            if mode == "append" and self.url.startswith("postgres"):
                # Polars looks for the table first. In a transaction, PostgreSQL does nothing more after it is missing.
                # Without one, the rows still get in all together or not at all.
                with self.open(autocommit=True) as connection:
                    frame.write_database(table, connection, if_table_exists=mode, engine="adbc")
            else:
                frame.write_database(table, self.address(), if_table_exists=mode, engine=self.adbc())

    def merge(self, frame: pl.DataFrame, table: str, keys: list[str]) -> None:
        engine = self.adbc()
        if engine is None:
            kind = self.url.split(":")[0]
            raise DefinitionError(f"It can merge into PostgreSQL and SQLite, not into {kind}", field="mode")
        from sqlalchemy import Column, MetaData, Table
        from sqlalchemy.dialects.postgresql.base import PGDialect
        from sqlalchemy.dialects.sqlite.base import SQLiteDialect

        schema, _, name = table.rpartition(".")
        target = Table(name, MetaData(), *(Column(column) for column in frame.columns), schema=schema or None)
        stage = Table(STAGE, MetaData(), *(Column(column) for column in frame.columns))
        dialect = SQLiteDialect() if self.url.startswith("sqlite") else PGDialect(paramstyle="named")
        place = dialect.identifier_preparer.format_table(target)
        with driver(), self.open() as connection, connection.cursor() as cursor:
            frame.write_database(STAGE, connection, engine=engine, engine_options={"temporary": True})
            cursor.execute(f"CREATE TABLE IF NOT EXISTS {place} AS SELECT * FROM {STAGE} WHERE 1 = 0")
            for statement in merge_statements(target, stage, keys):
                cursor.execute(str(statement.compile(dialect=dialect)))
            connection.commit()

    def open(self, *, autocommit: bool = False) -> Any:
        """A connection of its own, for what has to happen in one transaction, or in none."""
        if self.url.startswith("sqlite"):
            from adbc_driver_sqlite import dbapi as sqlite

            return sqlite.connect(self.url.removeprefix("sqlite:///"), autocommit=autocommit)
        from adbc_driver_postgresql import dbapi as postgresql

        return postgresql.connect(self.address(), autocommit=autocommit)

    def tables(self) -> list[str]:
        catalog = (
            "SELECT name AS name FROM sqlite_master WHERE type IN ('table', 'view')"
            if self.url.startswith("sqlite")
            else "SELECT table_schema || '.' || table_name AS name FROM information_schema.tables "
            "WHERE table_schema NOT IN ('information_schema', 'pg_catalog')"
        )
        return self.scan(Place(query=catalog)).collect().to_series().to_list()
