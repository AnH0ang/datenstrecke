import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.ops.base import Op


class DropNulls(Op):
    drop_nulls: list[str] = Field(description="Columns to test. Empty means all columns")

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        return frame.drop_nulls(self.drop_nulls or None)

    def export(self, context: Context) -> str:
        return f"drop_nulls({self.drop_nulls or None!r})"
