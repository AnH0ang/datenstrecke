from typing import Annotated, Any, Literal

from pydantic import Field

from datenstrecke.engine.ops.base_columns import BaseChange, BaseColumnsOp
from datenstrecke.engine.ops.kit import Kit


class Parsing(BaseChange):
    formats: Annotated[
        list[Annotated[str, Field(json_schema_extra={"format": "date_format"})]],
        Field(min_length=1, description="Formats such as %d.%m.%Y, tried in order. What fits none becomes null"),
    ]
    to: Literal["date", "datetime", "time"] = "date"


class ParseDates(BaseColumnsOp):
    parse_dates: Parsing = Field(description="Reads dates and times that are written as text")

    def change(self, column: Any, kit: Kit) -> Any:
        dtype = getattr(kit.pl, self.parse_dates.to.capitalize())
        first, *others = [column.str.strptime(dtype, form, strict=False) for form in self.parse_dates.formats]
        for other in others:
            first = first.fill_null(other)
        return first
