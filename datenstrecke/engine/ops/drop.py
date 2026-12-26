import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.ops.base import Columns, Op


class Drop(Op):
    drop: Columns = Field(description="Columns to remove")

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        return frame.drop(self.drop)

    def export(self, context: Context) -> str:
        return f"drop({self.drop!r})"
