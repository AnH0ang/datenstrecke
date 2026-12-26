from typing import Any, ClassVar, Literal

import polars as pl
from pydantic import Field, model_validator

from datenstrecke.engine.connections import Target
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.formats import FormatName
from datenstrecke.engine.nodes.base import EagerNode, Execution, Kind, Outcome, Reference
from datenstrecke.engine.nodes.source import connection_get


class Sink(EagerNode):
    """Writes a dataset to a connection."""

    kind: ClassVar[Kind] = "receipt"
    type: Literal["sink"] = "sink"
    input: Reference = Field(description="The node to write")
    connection: str = Field(description="The connection to write through")
    path: str | None = Field(default=None, description="The file to write")
    table: str | None = Field(default=None, description="The database table to write")
    format: FormatName | None = Field(default=None, description="Inferred from the file extension when omitted")
    options: dict[str, Any] = Field(default={}, description="Arguments for the Polars writer")
    mode: Literal["replace", "append", "merge"] = "replace"
    keys: list[str] = Field(default=[], description="Key columns for merge")

    @model_validator(mode="after")
    def one_place(self) -> "Sink":
        if (self.path is None) == (self.table is None):
            raise ValueError("Give one of path or table")
        if self.mode == "merge" and not self.keys:
            raise ValueError("merge needs keys")
        return self

    def references(self) -> dict[str, str]:
        return {"self": self.input}

    def target(self, context: Context) -> Target:
        path = context.text(self.path) if self.path else None
        return Target(
            path=path, table=self.table, format=self.format, options=self.options, mode=self.mode, keys=self.keys
        )

    def run(self, execution: Execution) -> Outcome:
        connection = connection_get(execution.context, self.connection)
        frame, target = execution.frames["self"], self.target(execution.context)
        connection.sink(frame, target)
        rows = frame.select(pl.len()).collect().item()
        receipt = {"connection": self.connection, "target": target.label(), "mode": self.mode, "rows": rows}
        return Outcome(receipt=receipt)
