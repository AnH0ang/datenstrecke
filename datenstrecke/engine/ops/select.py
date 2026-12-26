import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.ops.base import Columns, Op


class Select(Op):
    select: Columns = Field(description="Columns to keep, in order")

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        return frame.select(self.select)

    def export(self, context: Context) -> str:
        return f"select({self.select!r})"
