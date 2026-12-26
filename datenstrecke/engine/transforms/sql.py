from typing import ClassVar, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.transforms.base import DATA, LazyTransform, Port


class Sql(LazyTransform):
    """Transforms data with one Polars SQL statement. Every input is a table, named by its port."""

    takes: ClassVar[dict[str, Port]] = {}
    more: ClassVar[Port | None] = Port(required=False)

    type: Literal["sql"] = "sql"
    query: str = Field(description="One Polars SQL statement")

    def problems(self) -> list[tuple[str, str]]:
        return [] if self.inputs else [("inputs", "Name at least one input. Its port is the table name in the query")]

    def compile(self, inputs: Frames, context: Context) -> Frames:
        tables = pl.SQLContext({name: inputs[name] for name in self.inputs})
        return {DATA: tables.execute(context.render(self.query), eager=False)}
