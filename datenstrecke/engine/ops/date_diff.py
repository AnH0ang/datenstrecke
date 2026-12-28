from typing import Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.functions import working_days
from datenstrecke.engine.ops.base_computed import BaseComputedOp
from datenstrecke.engine.ops.fields import Expression, NewColumn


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
        # SQL knows no working days, so it only gives the two ends.
        ends = f"({context.render(span.from_)}) AS __from, ({context.render(span.to)}) AS __to"
        number = working_days(pl.col("__from"), pl.col("__to")).alias(span.into)
        return frame.sql(f"SELECT *, {ends} FROM self").with_columns(number).drop("__from", "__to")

    def export(self, context: Context) -> str:
        span = self.date_diff
        if span.unit != "working_day":
            return super().export(context)
        start, end = (f"pl.sql_expr({context.render(sql)!r})" for sql in (span.from_, span.to))
        return f"with_columns(ds.working_days({start}, {end}).alias({span.into!r}))"

    def expressions(self) -> dict[str, str]:
        return {"from": self.date_diff.from_, "to": self.date_diff.to}
