from typing import Annotated, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.family import Strict
from datenstrecke.engine.ops.base import Columns, Op


class Pivoting(Strict):
    on: str = Field(description="The column whose values become columns")
    on_columns: Annotated[list[str | int | bool], Field(min_length=1, description="The values to turn into columns")]
    index: Columns
    values: str
    aggregate: Literal["first", "last", "min", "max", "sum", "mean", "median", "len"] = "first"


class Pivot(Op):
    pivot: Pivoting = Field(description="Turns the values of a column into columns")

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        pivot = self.pivot
        return frame.pivot(
            pivot.on,
            on_columns=pivot.on_columns,
            index=pivot.index,
            values=pivot.values,
            aggregate_function=pivot.aggregate,
            maintain_order=True,
        )

    def export(self, context: Context) -> str:
        pivot = self.pivot
        return (
            f"pivot({pivot.on!r}, on_columns={pivot.on_columns!r}, index={pivot.index!r}, "
            f"values={pivot.values!r}, aggregate_function={pivot.aggregate!r}, maintain_order=True)"
        )
