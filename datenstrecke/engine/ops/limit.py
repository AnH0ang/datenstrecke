import polars as pl
from pydantic import Field, NonNegativeInt

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.ops.base import Op


class Limit(Op):
    limit: NonNegativeInt = Field(description="Number of rows to keep from the top")

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        return frame.limit(self.limit)

    def export(self, context: Context) -> str:
        return f"limit({self.limit})"
