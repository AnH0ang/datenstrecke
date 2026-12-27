from typing import Literal, override

from pydantic import Field

from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base_computed import BaseComputedOp
from datenstrecke.engine.ops.fields import Expression, NewColumn


class Span(BaseSpec):
    from_: Expression = Field(alias="from", description="The start: a column, or an expression")
    to: Expression = Field(description="The end, such as another column or ${run.date}")
    unit: Literal["second", "minute", "hour", "day", "week", "month", "quarter", "year"] = "day"
    into: NewColumn = Field(description="The column that gets the number")


class DateDiff(BaseComputedOp):
    date_diff: Span = Field(description="Counts the days, or other units, from one time to another")

    def computed(self, context: Context) -> dict[str, str]:
        span = self.date_diff
        return {span.into: f"DATEDIFF('{span.unit}', {context.render(span.from_)}, {context.render(span.to)})"}

    @override
    def expressions(self) -> dict[str, str]:
        return {"from": self.date_diff.from_, "to": self.date_diff.to}
