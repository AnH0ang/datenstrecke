from typing import Annotated, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.nodes.base import LazyNode, Name, Reference


class Sql(LazyNode):
    """Transforms data with one Polars SQL statement."""

    type: Literal["sql"] = "sql"
    inputs: Annotated[dict[Name, Reference], Field(min_length=1, description="Table name to node")]
    query: str = Field(description="One Polars SQL statement")

    def references(self) -> dict[str, str]:
        return dict(self.inputs)

    def compile(self, inputs: Frames, context: Context) -> Frames:
        tables = pl.SQLContext({name: inputs[name] for name in self.inputs})
        return {"": tables.execute(context.render(self.query), eager=False)}
