"""Data nodes: the named results of a flow. A transform writes one, or it is read from a connection."""

from datetime import datetime, timedelta
from typing import Annotated, Any, Literal

import polars as pl
from pydantic import Field, StringConstraints, model_validator

from datenstrecke.engine.checks import Check
from datenstrecke.engine.connections import Connection, Target
from datenstrecke.engine.durations import Duration, duration_parse
from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import Strict
from datenstrecke.engine.formats import FormatName

Name = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$")]
Kind = Literal["dataset", "model", "evaluation"]

# The fields that say where an external data node lives and how it is read or written.
PLACE = ("connection", "path", "table", "query", "format", "options", "refresh", "mode", "keys")


class Data(Strict):
    """One data node. Without a connection it is a snapshot in the store."""

    description: str = Field(default="", description="Markdown, shown on the canvas and in search")
    columns: dict[str, str] = Field(default={}, description="Descriptions of columns")
    group: str | None = Field(default=None, description="Draws a frame around the nodes that share it")
    checks: list[Check] = Field(default=[], description="Assertions on a new snapshot")
    stored: bool | None = Field(default=None, description="false keeps no snapshot: what reads it reads through it")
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

    @model_validator(mode="after")
    def one_place(self) -> "Data":
        places = sum(value is not None for value in (self.path, self.table, self.query))
        if self.connection is None:
            given = [name for name in PLACE[1:] if getattr(self, name) != type(self).model_fields[name].default]
            if given:
                raise ValueError(f"{given[0]} needs a connection")
        elif places != 1:
            raise ValueError("Give one of path, table or query")
        if self.mode == "merge" and not self.keys:
            raise ValueError("merge needs keys")
        return self

    @property
    def external(self) -> bool:
        return self.connection is not None

    @property
    def accumulates(self) -> bool:
        """Whether the place holds more than the rows of the last build."""
        return self.external and self.mode != "replace"

    def place(self) -> dict[str, Any]:
        """Where it lives. Part of the fingerprint of what reads or writes it."""
        return self.model_dump(mode="json", include=set(PLACE))

    def connected(self, context: Context) -> Connection:
        if self.connection not in context.connections:
            raise DefinitionError(
                f"Connection {self.connection} has no binding in {context.environment}",
                field="connection",
                code="no_binding",
            )
        return context.connections[self.connection]

    def target(self, context: Context) -> Target:
        return Target(
            path=context.text(self.path) if self.path else None,
            table=self.table,
            query=context.render(self.query) if self.query else None,
            format=self.format,
            options=self.options,
            mode=self.mode,
            keys=self.keys,
        )

    def scan(self, context: Context) -> pl.LazyFrame:
        """The rows as they are in the connection."""
        return self.connected(context).scan(self.target(context))

    def write(self, frame: pl.LazyFrame, context: Context) -> None:
        self.connected(context).sink(frame, self.target(context))

    def state(self, context: Context, now: datetime) -> str:
        """What a fingerprint knows about the rows behind a data node that is read."""
        connection = self.connected(context)
        if self.path is not None:
            return f"{connection.identity()}|{connection.state(self.target(context))}"
        if self.refresh == "never":
            return connection.identity()
        if self.refresh == "always":
            return f"{connection.identity()}|{now.isoformat()}"
        window = int(now.timestamp() // max(duration_parse(self.refresh), timedelta(seconds=1)).total_seconds())
        return f"{connection.identity()}|{self.refresh}:{window}"
