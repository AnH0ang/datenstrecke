from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal

import polars as pl
from pydantic import BeforeValidator, Field

from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.family import BaseSpec
from datenstrecke.core.messages import column_missing


class Condition(BaseSpec):
    """Keeps the rows for which it is true. The value is text, and the type of the column says how to read it."""

    column: str
    op: Literal["eq", "ne", "lt", "le", "gt", "ge", "contains", "starts_with", "null", "not_null"]
    # A number or a date in YAML is no text yet.
    value: Annotated[str, BeforeValidator(str, json_schema_input_type=str | float | bool)] = Field(
        default="", description="What the column is compared with. null and not_null need none"
    )

    def apply(self, frame: pl.LazyFrame) -> pl.LazyFrame:
        schema = frame.collect_schema()
        if self.column not in schema:
            raise DefinitionError(column_missing(self.column, schema))
        return frame.filter(self.expression(schema[self.column]))

    def expression(self, dtype: pl.DataType) -> pl.Expr:
        column = pl.col(self.column)
        text = column.cast(pl.String)
        match self.op:
            case "null":
                return column.is_null()
            case "not_null":
                return column.is_not_null()
            case "contains":
                return text.str.to_lowercase().str.contains(self.value.lower(), literal=True)
            case "starts_with":
                return text.str.to_lowercase().str.starts_with(self.value.lower())
            case _:
                # Categories compare by their text.
                compared = column if dtype.is_numeric() or dtype.is_temporal() or dtype == pl.Boolean else text
                # What is missing is not equal to anything, so it stays when a value is left out.
                return getattr(compared, "ne_missing" if self.op == "ne" else self.op)(self.read(dtype))

    def read(self, dtype: pl.DataType) -> Any:
        try:
            if dtype.is_numeric():
                return int(self.value) if self.value.strip().lstrip("+-").isdigit() else float(self.value)
            if dtype == pl.Boolean:
                return {"true": True, "false": False}[self.value.lower()]
            if dtype == pl.Date:
                return date.fromisoformat(self.value)
            if isinstance(dtype, pl.Datetime):
                moment = datetime.fromisoformat(self.value)
                # The Studio shows every time in UTC.
                return moment if dtype.time_zone is None else moment.replace(tzinfo=UTC)
        except (ValueError, KeyError) as error:
            raise DefinitionError(f"{self.value!r} does not fit {self.column}, which is of the type {dtype}") from error
        return self.value
