"""A small table whose rows stand in the flow itself."""

from datetime import date, datetime
from typing import Annotated, Any, Literal

import polars as pl
from pydantic import Field, NaiveDatetime, TypeAdapter, ValidationError

from datenstrecke.engine.dtypes import type_parse
from datenstrecke.engine.family import BaseSpec

type Cell = str | bool | int | float | date | datetime | None

READERS: dict[str, TypeAdapter[Any]] = {
    "Int64": TypeAdapter(int),
    "Float64": TypeAdapter(float),
    "Boolean": TypeAdapter(bool),
    "Date": TypeAdapter(date),
    "Datetime": TypeAdapter(NaiveDatetime),
}


def cell_read(value: Cell, kind: str) -> Any:
    """A value of the file as the type of its column."""
    if value is None:
        return None
    if kind == "String":
        return str(value).lower() if isinstance(value, bool) else str(value)
    return READERS[kind].validate_python(value)


class Values(BaseSpec):
    """The columns and the rows of a table that somebody typed in or pasted."""

    types: Annotated[
        dict[str, Literal["String", "Int64", "Float64", "Boolean", "Date", "Datetime"]],
        Field(min_length=1, description="Column to type, in the order of the columns"),
    ]
    rows: list[list[Cell]] = Field(
        default=[], max_length=1000, description="A list for each row, with one value or null per column"
    )

    def problems(self) -> list[tuple[str, str]]:
        """Field and message of every row that does not fit the columns."""
        found = []
        for index, row in enumerate(self.rows):
            if len(row) != len(self.types):
                message = f"Row {index + 1} has the wrong number of values: {len(row)} for {len(self.types)} columns"
                found.append((f"rows.{index}", message))
                continue
            for value, (name, kind) in zip(row, self.types.items(), strict=True):
                try:
                    cell_read(value, kind)
                except ValidationError:
                    found.append((f"rows.{index}", f"Row {index + 1}: {value!r} in {name} is no {kind}"))
        return found

    def frame(self) -> pl.LazyFrame:
        columns = {
            name: [cell_read(row[index], kind) for row in self.rows]
            for index, (name, kind) in enumerate(self.types.items())
        }
        return pl.LazyFrame(columns, schema={name: type_parse(kind) for name, kind in self.types.items()})
