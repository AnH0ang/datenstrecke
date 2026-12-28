"""Datasets: the named results of a flow. A transform writes one, or it is read from a connection."""

from datetime import datetime, timedelta
from typing import Any, Literal, Self

import polars as pl
from pydantic import Field, model_validator

from datenstrecke.engine.checks import BaseCheck
from datenstrecke.engine.connections import BaseConnection, Place
from datenstrecke.engine.durations import duration_parse
from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.values import Values

Kind = Literal["table", "model", "evaluation"]


class Dataset(Place):
    """One dataset. Without a connection it is a snapshot in the store."""

    description: str = Field(default="", description="Markdown, shown on the canvas and in search")
    columns: dict[str, str] = Field(default={}, description="Descriptions of columns")
    group: str | None = Field(default=None, description="Draws a frame around the nodes that share it")
    checks: list[BaseCheck] = Field(default=[], description="Assertions on a new snapshot")
    values: Values | None = Field(default=None, description="The rows themselves, for a small table that is typed in")
    stored: bool | None = Field(default=None, description="false keeps no snapshot: what reads it reads through it")

    @model_validator(mode="after")
    def one_place(self) -> Self:
        if self.connection is None:
            given = [name for name in Place.model_fields if getattr(self, name) != Place.model_fields[name].default]
            if given:
                raise ValueError(f"{given[0]} needs a connection")
        elif sum(value is not None for value in (self.path, self.table, self.query, self.request)) != 1:
            raise ValueError("Give one of path, table, query or request")
        elif self.values:
            raise ValueError("Give either a connection or values")
        if self.file_column and self.path is None:
            raise ValueError("file_column needs a path, because it names the files behind it")
        if self.mode == "merge" and not self.keys:
            raise ValueError("merge needs keys")
        return self

    @property
    def external(self) -> bool:
        return self.connection is not None

    @property
    def place(self) -> dict[str, Any]:
        """Where it lives. Part of the fingerprint of what reads or writes it."""
        return self.model_dump(mode="json", include=set(Place.model_fields))

    def connected(self, context: Context) -> BaseConnection:
        if self.connection not in context.connections:
            message = f"Connection {self.connection} has no binding in {context.environment}"
            raise DefinitionError(message, field="connection", code="no_binding")
        return context.connections[self.connection]

    def scan(self, context: Context) -> pl.LazyFrame:
        """The rows as they are in the connection, or as they were typed in."""
        if self.values:
            return self.values.frame()
        return self.connected(context).scan(self.filled(context))

    def head(self, context: Context, rows: int) -> pl.LazyFrame:
        """The first rows, for a check or a preview."""
        if self.values:
            return self.values.frame().head(rows)
        return self.connected(context).head(self.filled(context), rows)

    def write(self, frame: pl.LazyFrame, context: Context) -> None:
        self.connected(context).sink(frame, self.filled(context))

    def state(self, context: Context, now: datetime) -> str:
        """What a fingerprint knows about the rows behind a dataset that is read."""
        if self.values:
            return ""
        connection = self.connected(context)
        if known := connection.state(self.filled(context)):
            return f"{connection.identity()}|{known}"
        match self.refresh:
            case "never":
                return connection.identity()
            case "always":
                return f"{connection.identity()}|{now.isoformat()}"
            case interval:
                window = int(now.timestamp() // (duration_parse(interval) / timedelta(seconds=1)))
                return f"{connection.identity()}|{interval}:{window}"
