import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.ops.base import BaseOp


class Filter(BaseOp):
    filter: str = Field(description="Keeps the rows for which this is true")

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        return frame.sql(f"SELECT * FROM self WHERE {context.render(self.filter)}")

    def export(self, context: Context) -> str:
        return f"filter(pl.sql_expr({context.render(self.filter)!r}))"
