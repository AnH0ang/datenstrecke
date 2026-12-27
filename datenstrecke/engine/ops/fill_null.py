from typing import Literal

import polars as pl
from pydantic import Field, model_validator

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseOp, Columns


class Fill(BaseSpec):
    columns: Columns
    value: bool | int | float | str | None = None
    strategy: Literal["forward", "backward", "min", "max", "mean", "zero", "one"] | None = None

    @model_validator(mode="after")
    def one_source(self) -> "Fill":
        if (self.value is None) == (self.strategy is None):
            raise ValueError("Give either value or strategy")
        return self


class FillNull(BaseOp):
    fill_null: Fill = Field(description="Replaces nulls by a value or a strategy")

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        fill = self.fill_null
        return frame.with_columns(pl.col(fill.columns).fill_null(value=fill.value, strategy=fill.strategy))

    def export(self, context: Context) -> str:
        fill = self.fill_null
        source = f"strategy={fill.strategy!r}" if fill.strategy else repr(fill.value)
        return f"with_columns(pl.col({fill.columns!r}).fill_null({source}))"
