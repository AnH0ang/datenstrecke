from typing import Any, Literal, Self

from pydantic import Field

from datenstrecke.engine.connections.formats import FormatName
from datenstrecke.engine.connections.request import Request
from datenstrecke.engine.durations import Duration
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import BaseSpec, unset


class Place(BaseSpec):
    """Where a dataset lives outside the store, and how it is read or written there."""

    connection: str | None = Field(default=None, description="The connection it lives in, which makes it external")
    path: str | None = Field(default=None, description="A file, or to read a pattern such as events/*.parquet")
    table: str | None = Field(default=None, description="A table of a database, or of an Iceberg catalog")
    query: str | None = Field(default=None, description="To read: a query that runs in the database")
    request: Request | None = Field(
        default=None, exclude_if=unset, description="To read: what to ask a web service, or the address of a file there"
    )
    format: FormatName | None = Field(default=None, description="Inferred from the file extension when omitted")
    file_column: str | None = Field(
        default=None, exclude_if=unset, description="To read: a new column with the file that each row comes from"
    )
    options: dict[str, Any] = Field(default={}, description="Arguments for the Polars reader or writer")
    refresh: Literal["always", "never"] | Duration = Field(
        default="always",
        description="To read from a database or a service: always, never or an interval such as 1h",
    )
    mode: Literal["replace", "append", "merge"] = Field(default="replace", description="How a transform writes it")
    keys: list[str] = Field(default=[], description="Key columns for merge")

    def filled(self, context: Context) -> Self:
        """The place with its variables filled in."""
        filled = {
            "path": context.text(self.path) if self.path else self.path,
            "query": context.render(self.query) if self.query else self.query,
            "request": self.request.filled(context) if self.request else self.request,
        }
        return self.model_copy(update=filled)
