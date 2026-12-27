from abc import ABC, abstractmethod
from typing import Any, ClassVar, Literal, Self

import polars as pl
from pydantic import BaseModel, Field

from datenstrecke.engine.connections.formats import FormatName
from datenstrecke.engine.durations import Duration
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import Strict, Typed


class Place(Strict):
    """Where a dataset lives outside the store, and how it is read or written there."""

    connection: str | None = Field(default=None, description="The connection it lives in, which makes it external")
    path: str | None = Field(default=None, description="A file, or to read a pattern such as events/*.parquet")
    table: str | None = Field(default=None, description="A database table")
    query: str | None = Field(default=None, description="To read: a query that runs in the database")
    format: FormatName | None = Field(default=None, description="Inferred from the file extension when omitted")
    options: dict[str, Any] = Field(default={}, description="Arguments for the Polars reader or writer")
    refresh: Literal["always", "never"] | Duration = Field(
        default="always", description="To read from a database: always, never or an interval such as 1h"
    )
    mode: Literal["replace", "append", "merge"] = Field(default="replace", description="How a transform writes it")
    keys: list[str] = Field(default=[], description="Key columns for merge")

    def filled(self, context: Context) -> Self:
        """The place with its variables filled in."""
        path = context.text(self.path) if self.path else self.path
        return self.model_copy(update={"path": path, "query": context.render(self.query) if self.query else self.query})


class Entry(BaseModel):
    name: str
    path: str
    kind: Literal["directory", "file", "table"]
    size: int | None = None


class Connection(Typed, ABC):
    """A named external store or database. A new type is one class, in `files` or `database` or in a plugin."""

    registry: ClassVar[dict[str, Any]] = {}
    secrets: ClassVar[tuple[str, ...]] = ()
    """Fields that never leave the server."""

    @abstractmethod
    def identity(self) -> str:
        """Where it points, without secrets. Part of the fingerprint of what reads from it."""

    @abstractmethod
    def scan(self, place: Place) -> pl.LazyFrame: ...

    @abstractmethod
    def sink(self, frame: pl.LazyFrame, place: Place) -> None: ...

    @abstractmethod
    def state(self, place: Place) -> str:
        """Changes when the data at the place changes."""

    @abstractmethod
    def browse(self, prefix: str = "") -> list[Entry]: ...
