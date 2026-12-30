from datetime import date

import polars as pl
from pydantic import BaseModel

from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.explorations.types.condition import Condition


class Choice(BaseModel):
    """What somebody wants to see of a column: some of its values, or what lies between two of them."""

    column: str
    values: list[str] = []
    """As text. What is missing is called null, as on the axis of a chart."""
    low: str = ""
    high: str = ""

    def apply(self, frame: pl.LazyFrame) -> pl.LazyFrame:
        """A table without the column stays as it is."""
        dtype = frame.collect_schema().get(self.column)
        if dtype is None:
            return frame
        column = pl.col(self.column)
        if self.values:
            frame = frame.filter(column.cast(pl.String).fill_null("null").is_in(self.values))
        for op, bound in (("ge", self.low), ("le", self.high)):
            if not bound:
                continue
            if isinstance(dtype, pl.Datetime):
                # A day is chosen, and the whole of it counts. The Studio shows every time in UTC.
                moments = column.dt.convert_time_zone("UTC") if dtype.time_zone else column
                frame = frame.filter(getattr(moments.dt.date(), op)(self.day(bound)))
            else:
                frame = Condition.model_validate({"column": self.column, "op": op, "value": bound}).apply(frame)
        return frame

    def day(self, bound: str) -> date:
        try:
            return date.fromisoformat(bound[:10])
        except ValueError as error:
            raise DefinitionError(f"{bound!r} is no date, and {self.column} needs one") from error
