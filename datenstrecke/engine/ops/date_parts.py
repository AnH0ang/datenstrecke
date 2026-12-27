from typing import Annotated, Any, Literal

from pydantic import Field

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import Column
from datenstrecke.engine.ops.kit import Kit

Part = Literal[
    "date", "year", "quarter", "month", "week", "day", "weekday", "weekend", "day_of_year", "hour", "minute", "second"
]


class Parts(BaseSpec):
    column: Column
    parts: Annotated[
        list[Part], Field(min_length=1, description="A new column for each. Weekdays count from Monday, 1")
    ]
    prefix: str | None = Field(default=None, description="How the new names start. Without it, with the old name and _")


class DateParts(BaseBuiltOp):
    date_parts: Parts = Field(description="Takes the year, the weekday and other parts of a date")

    def build(self, kit: Kit) -> Any:
        spec = self.date_parts
        time = kit.pl.col(spec.column).dt
        special = {"day_of_year": "ordinal_day", "weekend": "weekday"}
        found = {part: getattr(time, special.get(part, part))() for part in spec.parts}
        if "weekend" in found:
            found["weekend"] = found["weekend"] >= 6
        prefix = f"{spec.column}_" if spec.prefix is None else spec.prefix
        return kit.lf.with_columns([value.alias(f"{prefix}{part}") for part, value in found.items()])
