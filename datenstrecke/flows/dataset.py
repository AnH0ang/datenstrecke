"""Datasets: the named results of a flow. A transform writes one, or it is read from a connection."""

from datetime import datetime, timedelta
from typing import Annotated, Any, Literal, Self

import polars as pl
from pydantic import Field, StringConstraints, model_validator

from datenstrecke.checks import BaseCheck
from datenstrecke.checks.schema import SchemaContract
from datenstrecke.connections.types import BaseConnection, Place
from datenstrecke.connections.types.shared import SHARED
from datenstrecke.core.dtypes import type_parse
from datenstrecke.core.durations import Duration, duration_parse
from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.expressions import Context
from datenstrecke.core.family import unset
from datenstrecke.core.names import Name, ProjectNames
from datenstrecke.flows.values import Values

Trust = Literal["certified", "deprecated"]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]


class Dataset(Place):
    """One dataset. Without a connection it is a snapshot in the store."""

    description: str = Field(default="", description="Markdown, shown on the canvas and in search")
    columns: dict[str, str] = Field(default={}, description="Descriptions of columns")
    owner: str = Field(
        default="", max_length=200, exclude_if=unset, description="Who answers for it: a person, a team or an address"
    )
    tags: list[Tag] = Field(default=[], exclude_if=unset, description="Words to find it by")
    trust: Trust | None = Field(
        default=None,
        exclude_if=unset,
        description="Whether others should build on it. What reads a deprecated dataset gets a warning",
    )
    instead: Name | None = Field(
        default=None, exclude_if=unset, description="The dataset to use in the place of this deprecated one"
    )
    shared: ProjectNames = Field(
        default=False,
        exclude_if=lambda shared: not shared,
        description="The projects that may read its snapshot in prod, or true for every project on the server",
    )
    max_age: Duration | None = Field(
        default=None,
        exclude_if=unset,
        description="How old its snapshot in prod may get, such as 26h. The server tells when it is older",
    )
    incremental: bool = Field(
        default=False,
        exclude_if=lambda incremental: not incremental,
        description="To read files: a build reads only the ones that are new or have changed. It needs file_column",
    )
    group: str | None = Field(
        default=None, description="Draws a frame around the nodes that share it. sales/cleaning is one in another"
    )
    checks: list[BaseCheck] = Field(default=[], description="Assertions on a new snapshot")
    values: Values | None = Field(default=None, description="The rows themselves, for a small table that is typed in")
    stored: bool | None = Field(default=None, description="false keeps no snapshot: what reads it reads through it")

    @model_validator(mode="after")
    def one_place(self) -> Self:
        if self.dataset:
            fields = {*Place.model_fields, "values"} - {"dataset"}
            others = [name for name in fields if getattr(self, name) != type(self).model_fields[name].default]
            if others:
                raise ValueError(f"{min(others)} does not go with dataset, which says all that is needed")
        elif self.connection is None:
            given = [name for name in Place.model_fields if getattr(self, name) != Place.model_fields[name].default]
            if given:
                raise ValueError(f"{given[0]} needs a connection")
        elif sum(value is not None for value in (self.path, self.table, self.query, self.request)) != 1:
            raise ValueError("Give one of path, table, query or request")
        elif self.values:
            raise ValueError("Give either a connection or values")
        if self.file_column and self.path is None:
            raise ValueError("file_column needs a path, because it names the files behind it")
        if self.incremental and self.file_column is None:
            raise ValueError("incremental needs file_column, because it tells which rows belong to a file")
        if self.incremental and self.stored is False:
            raise ValueError("incremental keeps the rows of the last snapshot, so there has to be one. Remove stored")
        if self.mode == "merge" and not self.keys:
            raise ValueError("merge needs keys")
        if self.request and self.request.method == "POST" and self.stored is False:
            raise ValueError("A POST needs a snapshot, or every reader would send it again. Leave stored out")
        return self

    @model_validator(mode="after")
    def instead_of_a_deprecated_one(self) -> Self:
        if self.instead and self.trust != "deprecated":
            raise ValueError("instead needs trust: deprecated")
        return self

    @property
    def external(self) -> bool:
        return self.connection is not None or self.dataset is not None

    @property
    def shared_names(self) -> list[str]:
        """The projects that may read it. A star stands for every one."""
        return self.shared if isinstance(self.shared, list) else ["*"] * self.shared

    def shared_with(self, project: str) -> bool:
        return project in self.shared if isinstance(self.shared, list) else self.shared

    @property
    def place(self) -> dict[str, Any]:
        """Where it lives. Part of the fingerprint of what reads or writes it."""
        return self.model_dump(mode="json", include=set(Place.model_fields))

    @property
    def pinned(self) -> pl.Schema:
        """The columns that a `schema` check says it has, with their types."""
        contracts = [check.contract for check in self.checks if isinstance(check, SchemaContract)]
        return pl.Schema({name: type_parse(kind) for contract in contracts for name, kind in contract.items()})

    def connected(self, context: Context) -> BaseConnection:
        if self.dataset:
            if SHARED not in context.connections:
                message = f"Only the server can read {self.dataset}, because it belongs to another project"
                raise DefinitionError(message, field="dataset", code="needs_server")
            return context.connections[SHARED]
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
