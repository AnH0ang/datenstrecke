"""What every connection to a database has in common. They differ in how they connect and in how rows get in."""

import re
from abc import abstractmethod
from typing import Any, ClassVar

import polars as pl

from datenstrecke.engine.connections.base import BaseConnection, Entry
from datenstrecke.engine.connections.place import Place
from datenstrecke.engine.errors import DefinitionError


class BaseDatabaseConnection(BaseConnection):
    table_names: ClassVar[str] = r"[A-Za-z_][\w$]*(\.[A-Za-z_][\w$]*){0,2}"
    """What a table can be called. Nothing else gets into a statement."""

    @abstractmethod
    def source(self) -> dict[str, Any]:
        """The arguments of `pl.scan_database` that say where to connect."""

    @abstractmethod
    def tables(self) -> list[str]: ...

    @abstractmethod
    def write(self, frame: pl.DataFrame, table: str, mode: str) -> None:
        """Replace a table, or append to it. A table that is missing is created."""

    def table(self, place: Place) -> str:
        if not re.fullmatch(self.table_names, place.table or ""):
            raise DefinitionError(f"{place.table!r} is not a table name", field="table")
        return str(place.table)

    def scan(self, place: Place) -> pl.LazyFrame:
        source, kind = (place.query, "query") if place.query else (self.table(place), "table")
        return pl.scan_database(source, source_type=kind, **self.source(), **place.options)

    def sink(self, frame: pl.LazyFrame, place: Place) -> None:
        if place.mode == "merge":
            raise DefinitionError("A database table can be replaced or appended to, not merged", field="mode")
        self.write(frame.collect(), self.table(place), place.mode)

    def state(self, place: Place) -> str:
        """Unknown without a query."""
        return ""

    def browse(self, prefix: str = "") -> list[Entry]:
        return [Entry(name=name, path=name, kind="table") for name in sorted(self.tables()) if name.startswith(prefix)]
