from datetime import date, datetime, timedelta
from typing import Any, Literal

import polars as pl
from pydantic import Field, model_validator

from datenstrecke.engine.connections import Connection, Target
from datenstrecke.engine.durations import Duration, duration_parse
from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.formats import FormatName
from datenstrecke.engine.nodes.base import LazyNode


class Source(LazyNode):
    """Reads external data."""

    type: Literal["source"] = "source"
    connection: str = Field(description="The connection to read through")
    path: str | None = Field(default=None, description="A file, or a pattern such as events/*.parquet")
    table: str | None = Field(default=None, description="A database table")
    query: str | None = Field(default=None, description="A query that runs in the database")
    format: FormatName | None = Field(default=None, description="Inferred from the file extension when omitted")
    options: dict[str, Any] = Field(default={}, description="Arguments for the Polars reader")
    refresh: Literal["always", "never"] | Duration = Field(
        default="always", description="For databases: always, never or an interval such as 1h"
    )

    @model_validator(mode="after")
    def one_place(self) -> "Source":
        if sum(value is not None for value in (self.path, self.table, self.query)) != 1:
            raise ValueError("Give one of path, table or query")
        return self

    @property
    def stored(self) -> bool:
        # Files are scanned in place. A database is read once per build, so every consumer sees the same rows.
        return self.materialize if self.materialize is not None else self.path is None

    def references(self) -> dict[str, str]:
        return {}

    def connected(self, context: Context) -> Connection:
        return connection_get(context, self.connection)

    def target(self, context: Context) -> Target:
        path = context.text(self.path) if self.path else None
        query = context.render(self.query) if self.query else None
        return Target(path=path, table=self.table, query=query, format=self.format, options=self.options)

    def compile(self, inputs: Frames, context: Context) -> Frames:
        return {"": self.connected(context).scan(self.target(context))}

    def state(self, context: Context, now: datetime) -> str:
        """What the fingerprint knows about the data behind the source."""
        connection = self.connected(context)
        if self.path is not None:
            return f"{connection.identity()}|{connection.state(self.target(context))}"
        if self.refresh == "never":
            return connection.identity()
        if self.refresh == "always":
            return f"{connection.identity()}|{now.isoformat()}"
        window = int(now.timestamp() // max(duration_parse(self.refresh), timedelta(seconds=1)).total_seconds())
        return f"{connection.identity()}|{self.refresh}:{window}"


def connection_get(context: Context, name: str) -> Connection:
    if name not in context.connections:
        raise DefinitionError(
            f"Connection {name} has no binding in {context.environment}", field="connection", code="no_binding"
        )
    return context.connections[name]


def frame_cut(frame: pl.LazyFrame, rows: int | None) -> pl.LazyFrame:
    return frame if rows is None else frame.head(rows)


def day_of(value: date | datetime) -> date:
    return value.date() if isinstance(value, datetime) else value
