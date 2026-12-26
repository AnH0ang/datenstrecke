import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.ops.base import Columns, Op


class Explode(Op):
    explode: Columns = Field(description="List columns to turn into rows")

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        return frame.explode(self.explode)

    def export(self, context: Context) -> str:
        return f"explode({self.explode!r})"
