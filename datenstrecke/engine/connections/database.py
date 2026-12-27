import re
from collections.abc import Generator
from contextlib import contextmanager
from typing import Any, ClassVar, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.connections.base import BaseConnection, Entry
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


class Database(BaseConnection):
    """Any database that Polars has a driver for."""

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

    def table(self, place: Place) -> str:
        if not re.fullmatch(r"[A-Za-z_][\w$]*(\.[A-Za-z_][\w$]*){0,2}", place.table or ""):
            raise DefinitionError(f"{place.table!r} is not a table name", field="table")
        return str(place.table)

    def scan(self, place: Place) -> pl.LazyFrame:
        source, kind = (place.query, "query") if place.query else (self.table(place), "table")
        with driver():
            return pl.scan_database(source, self.address(), source_type=kind, driver=self.adbc(), **place.options)

    def sink(self, frame: pl.LazyFrame, place: Place) -> None:
        if place.mode == "merge":
            raise DefinitionError("A database table can be replaced or appended to, not merged", field="mode")
        with driver():
            frame.collect().write_database(
                self.table(place), self.address(), if_table_exists=place.mode, engine=self.adbc()
            )

    def state(self, place: Place) -> str:
        """Unknown without a query. The `refresh` policy of the dataset decides instead."""
        return ""

    def browse(self, prefix: str = "") -> list[Entry]:
        catalog = (
            "SELECT name AS name FROM sqlite_master WHERE type IN ('table', 'view') ORDER BY 1"
            if self.url.startswith("sqlite")
            else "SELECT table_schema || '.' || table_name AS name FROM information_schema.tables "
            "WHERE table_schema NOT IN ('information_schema', 'pg_catalog') ORDER BY 1"
        )
        names = self.scan(Place(query=catalog)).collect().to_series()
        return [Entry(name=name, path=name, kind="table") for name in names if name.startswith(prefix)]
