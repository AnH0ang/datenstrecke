from typing import Any, override

import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseOp
from datenstrecke.engine.ops.fields import Condition, OutputPort
from datenstrecke.engine.ops.kit import Kit


class Filtering(BaseSpec):
    where: Condition = Field(description="A condition for one row")
    rest: OutputPort = Field(description="An output of the transform, which gets the other rows")


class Filter(BaseOp):
    filter: Condition | Filtering = Field(description="Keeps the rows for which this is true")

    def where(self, context: Context) -> str:
        return context.render(self.filter.where if isinstance(self.filter, Filtering) else self.filter)

    @override
    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        return frame.sql(f"SELECT * FROM self WHERE {self.where(context)}")

    @override
    def export(self, context: Context) -> str:
        return f"filter(pl.sql_expr({self.where(context)!r}))"

    @override
    def outputs(self) -> list[str]:
        return [self.filter.rest] if isinstance(self.filter, Filtering) else []

    @override
    def others(self, kit: Kit) -> dict[str, Any]:
        # Also the rows for which nobody can tell, because a value is missing.
        others = f"({self.where(kit.context)}) IS NOT TRUE"
        return {port: kit.lf.filter(kit.pl.sql_expr(others)) for port in self.outputs()}
