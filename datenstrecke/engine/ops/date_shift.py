from typing import Any, Literal

from pydantic import Field

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import Column, NewColumn
from datenstrecke.engine.ops.kit import Kit


class Shift(BaseSpec):
    column: Column = Field(description="The column with the date or the time")
    by: int | Column = Field(description="A number, or a column that holds one. A negative one goes back")
    unit: Literal["day", "working_day", "week", "month", "quarter", "year"] = "day"
    into: NewColumn | None = Field(default=None, description="A new column for the result. Without it, column changes")


class DateShift(BaseBuiltOp):
    date_shift: Shift = Field(description="Moves a date forward or back by days, working days or months")

    def build(self, kit: Kit) -> Any:
        spec = self.date_shift
        by = kit.pl.col(spec.by) if isinstance(spec.by, str) else spec.by
        moved = kit.ds.date_shift(kit.pl.col(spec.column), by, unit=spec.unit)
        return kit.lf.with_columns(moved.alias(spec.into or spec.column))
