from typing import Any, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base_computed import BaseComputedOp
from datenstrecke.engine.ops.fields import Expression, NewColumn
from datenstrecke.engine.ops.kit import Kit


class Span(BaseSpec):
    from_: Expression = Field(alias="from", description="The start: a column, or an expression")
    to: Expression = Field(description="The end, such as another column or ${run.date}")
    unit: Literal["second", "minute", "hour", "day", "working_day", "week", "month", "quarter", "year"] = "day"
    into: NewColumn = Field(description="The column that gets the number")


class DateDiff(BaseComputedOp):
    date_diff: Span = Field(description="Counts the days, or other units, from one time to another")

    def computed(self, context: Context) -> dict[str, str]:
        span = self.date_diff
        return {span.into: f"DATEDIFF('{span.unit}', {context.render(span.from_)}, {context.render(span.to)})"}

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        span = self.date_diff
        if span.unit != "working_day":
            return super().apply(frame, frames, context)
        return self.working_days(Kit(frame, frames, context))

    def export(self, context: Context) -> str:
        span = self.date_diff
        if span.unit != "working_day":
            return super().export(context)
        return repr(self.working_days(Kit.written([], context))).removeprefix("lf.")

    def working_days(self, kit: Kit) -> Any:
        """SQL knows no working days, so it only gives the two ends."""
        span = self.date_diff
        ends = {"__from": kit.context.render(span.from_), "__to": kit.context.render(span.to)}
        number = kit.ds.working_days(kit.pl.col("__from"), kit.pl.col("__to")).alias(span.into)
        return kit.lf.pipe(kit.ds.with_sql, ends).with_columns(number).drop("__from", "__to")

    def expressions(self) -> dict[str, str]:
        return {"from": self.date_diff.from_, "to": self.date_diff.to}
