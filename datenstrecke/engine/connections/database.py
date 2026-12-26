import re
from collections.abc import Iterator
from contextlib import contextmanager
from typing import ClassVar, Literal
from urllib.parse import quote, urlsplit, urlunsplit

import polars as pl
from pydantic import Field

from datenstrecke.engine.connections.base import Connection, Entry, Target
from datenstrecke.engine.errors import DefinitionError

TABLE = re.compile(r"^[A-Za-z_][\w$]*(\.[A-Za-z_][\w$]*){0,2}$")


# These come with their driver. It reports a wrong password at once, where the usual one keeps trying for minutes.
ADBC = ("postgresql", "postgres", "sqlite")


@contextmanager
def driver() -> Iterator[None]:
    """Polars names the missing package for `pip`, but the environment of a project comes from its lockfile."""
    try:
        yield
    except ModuleNotFoundError as error:
        advice = (
            "Add the driver to the dependencies of the project, or lock them again if it was made before this version"
        )
        raise DefinitionError(f"{error}. {advice}", field="connection") from error


class Database(Connection):
    """Any database that Polars has a driver for."""

    secrets: ClassVar[tuple[str, ...]] = ("password",)
    kind: ClassVar[Literal["files", "database"]] = "database"
    type: Literal["database"] = "database"
    url: str = Field(description="Such as postgresql://user@host:5432/name, without the password")
    password: str = ""

    def address(self) -> str:
        parts = urlsplit(self.url)
        if not self.password or not parts.hostname:
            return self.url
        user, host = parts.netloc.rsplit("@", 1) if "@" in parts.netloc else ("", parts.netloc)
        return urlunsplit(parts._replace(netloc=f"{user.split(':')[0]}:{quote(self.password, safe='')}@{host}"))

    @property
    def adbc(self) -> bool:
        return urlsplit(self.url).scheme in ADBC

    def identity(self) -> str:
        return self.url

    def table(self, target: Target) -> str:
        if not target.table or not TABLE.match(target.table):
            raise DefinitionError(f"{target.table!r} is not a table name", field="table")
        return target.table

    def scan(self, target: Target) -> pl.LazyFrame:
        what, kind = (target.query, "query") if target.query else (self.table(target), "table")
        with driver():
            return pl.scan_database(
                what, self.address(), source_type=kind, driver="adbc" if self.adbc else None, **target.options
            )

    def sink(self, frame: pl.LazyFrame, target: Target) -> None:
        if target.mode == "merge":
            raise DefinitionError("A database table can be replaced or appended to, not merged", field="mode")
        with driver():
            frame.collect().write_database(
                self.table(target), self.address(), if_table_exists=target.mode, engine="adbc" if self.adbc else None
            )

    def state(self, target: Target) -> str:
        """Unknown without a query. The `refresh` policy of the node decides instead."""
        return ""

    def browse(self, prefix: str = "") -> list[Entry]:
        catalog = (
            "SELECT name AS name FROM sqlite_master WHERE type IN ('table', 'view') ORDER BY 1"
            if self.url.startswith("sqlite")
            else "SELECT table_schema || '.' || table_name AS name FROM information_schema.tables "
            "WHERE table_schema NOT IN ('information_schema', 'pg_catalog') ORDER BY 1"
        )
        names = self.scan(Target(query=catalog)).collect().to_series().to_list()
        return [Entry(name=name, path=name, kind="table") for name in names if name.startswith(prefix)]
