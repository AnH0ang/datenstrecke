"""The cells of a spreadsheet as a table, and a table as cells."""

import math
from collections.abc import Iterator, Sequence
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from itertools import zip_longest
from typing import Any, NamedTuple

import polars as pl
import polars.selectors as cs

from datenstrecke.connections.types.empty import EmptyAnswer
from datenstrecke.core.exceptions import DefinitionError

ZERO = datetime(1899, 12, 30)
"""Day 0 of a spreadsheet. A date is the number of days since then, and the time of the day what is behind the point."""
FIRST, LAST = (date.min - ZERO.date()).days, (date.max - ZERO.date()).days
EXACT = 2**53
"""A cell holds a number as a float, which leaves out digits of a whole number above this."""
ERRORS = {"#N/A", "#REF!", "#VALUE!", "#DIV/0!", "#NAME?", "#NUM!", "#NULL!", "#ERROR!"}
"""What stands in a cell whose formula has failed."""

type Rows = Sequence[Sequence[Any]]


class Cell(NamedTuple):
    value: Any
    """As it was calculated. A date is a number here."""
    shown: Any
    """The same, but with a date as the spreadsheet writes it. Only so can it be told from a number."""

    @property
    def kind(self) -> str:
        if self.value in ("", None) or (isinstance(self.value, str) and self.value in ERRORS):
            return "empty"
        if isinstance(self.value, bool):
            return "bool"
        if isinstance(self.value, str):
            return "text"
        return "moment" if isinstance(self.shown, str) and FIRST <= self.value < LAST else "number"

    @property
    def text(self) -> str:
        return str(self.shown).upper() if self.kind == "bool" else str(self.shown)


# ------------------------------------------------------------------ from cells


def cells_read(tab: str, values: Rows, shown: Rows) -> pl.DataFrame:
    """The table that starts in the first row, with the names of its columns. Rows without a value are left out."""
    rows = [
        # Somebody can have changed the spreadsheet between the two answers.
        [Cell(value, both[index] if index < len(both) else value) for index, value in enumerate(row)]
        for row, both in zip_longest(values, shown[: len(values)], fillvalue=())
    ]
    header, body = rows[:1], [row for row in rows[1:] if any(cell.kind != "empty" for cell in row)]
    width = max(map(len, rows), default=0)
    columns = [[row[index] if index < len(row) else Cell("", "") for row in body] for index in range(width)]
    names = names_read(tab, header[0] if header else [], columns)
    if not body:
        raise EmptyAnswer(pl.Schema(dict.fromkeys(names.values(), pl.String)))
    return pl.DataFrame([column_read(name, columns[index]) for index, name in names.items()])


def names_read(tab: str, header: Sequence[Cell], columns: list[list[Cell]]) -> dict[int, str]:
    """The name of each column by its place. Every column needs one of its own, unless there is nothing in it."""
    names: dict[int, str] = {}
    for index, column in enumerate(columns):
        name = header[index].text if index < len(header) and header[index].kind != "empty" else ""
        if not name.strip():
            if any(cell.kind != "empty" for cell in column):
                message = f"Column {letters(index)} of the tab {tab} has values, but no name in the first row"
                raise DefinitionError(message, field="table")
            continue
        if name in names.values():
            first = next(place for place, known in names.items() if known == name)
            message = f"The columns {letters(first)} and {letters(index)} of the tab {tab} are both called {name}"
            raise DefinitionError(f"{message}. Give each a name of its own in the first row", field="table")
        names[index] = name
    return names


def letters(index: int) -> str:
    """The name of a column in a spreadsheet: A to Z, and then AA."""
    before, last = divmod(index, 26)
    return f"{letters(before - 1) if before else ''}{chr(ord('A') + last)}"


def column_read(name: str, cells: list[Cell]) -> pl.Series:
    """The type that holds every value of a column. Where the kinds are mixed, that is a text."""
    kinds = {cell.kind for cell in cells} - {"empty"}
    known = [None if cell.kind == "empty" else cell.value for cell in cells]
    if not kinds or kinds == {"bool"}:
        return pl.Series(name, known, dtype=pl.Boolean if kinds else pl.Null)
    if kinds == {"number"}:
        whole = all(value is None or (isinstance(value, int) and abs(value) <= EXACT) for value in known)
        return pl.Series(name, known, dtype=pl.Int64 if whole else pl.Float64, strict=False)
    if kinds == {"moment"}:
        return moments_read(name, known)
    return pl.Series(name, [None if cell.kind == "empty" else cell.text for cell in cells], dtype=pl.String)


def moments_read(name: str, days: list[float | None]) -> pl.Series:
    """Dates, times of a day, or both, as far as the numbers say it. A spreadsheet knows no time zone."""
    known = [day for day in days if day is not None]
    # A float is not exact, and nobody types a time to less than a millisecond.
    found = [None if day is None else ZERO + timedelta(milliseconds=round(day * 86_400_000)) for day in days]
    if all(0 <= day < 1 for day in known):
        return pl.Series(name, [moment and moment.time() for moment in found], dtype=pl.Time)
    dtype = pl.Date if all(float(day).is_integer() for day in known) else pl.Datetime("us")
    return pl.Series(name, found, dtype=pl.Datetime("us")).cast(dtype)


# -------------------------------------------------------------------- to cells


def cells_header(names: Sequence[str]) -> dict[str, Any]:
    return {"values": [cell_write(name) for name in names]}


def cells_write(frame: pl.DataFrame) -> Iterator[dict[str, Any]]:
    """Each row as Google wants it. A text stays one, also when it starts like a formula."""
    for row in cells_ready(frame).iter_rows():
        yield {"values": [cell_write(value) for value in row]}


def cells_ready(frame: pl.DataFrame) -> pl.DataFrame:
    """The columns in types that a cell can hold without a loss."""
    for name, dtype in frame.schema.items():
        if dtype.is_nested() or dtype in (pl.Binary, pl.Duration, pl.Object):
            raise DefinitionError(f"No cell of a spreadsheet holds {name}, which is {dtype}. Convert it first")
    whole = frame.select(cs.integer().cast(pl.Int128))
    long = [values.name for values in whole if not values.is_between(-EXACT, EXACT).all()]
    return frame.with_columns(
        pl.col(long).cast(pl.String),
        cs.datetime(time_zone="*").dt.convert_time_zone("UTC").dt.replace_time_zone(None),
        (cs.categorical() | cs.enum()).cast(pl.String),
    )


def cell_write(value: Any) -> dict[str, Any]:
    """One cell. Without a value it is empty, and so is one that cannot be calculated, such as NaN."""
    match value:
        case None:
            return {}
        case bool():
            return {"userEnteredValue": {"boolValue": value}}
        case str():
            return {"userEnteredValue": {"stringValue": value}}
        case datetime():
            return moment_write((value - ZERO) / timedelta(days=1), "DATE_TIME", "yyyy-mm-dd hh:mm:ss")
        case date():
            return moment_write((value - ZERO.date()).days, "DATE", "yyyy-mm-dd")
        case time():
            passed = timedelta(
                hours=value.hour, minutes=value.minute, seconds=value.second, microseconds=value.microsecond
            )
            return moment_write(passed / timedelta(days=1), "TIME", "hh:mm:ss")
        case Decimal():
            return {"userEnteredValue": {"numberValue": float(value)}}
        case int() | float():
            return {"userEnteredValue": {"numberValue": value}} if math.isfinite(value) else {}
    raise DefinitionError(f"No cell of a spreadsheet holds {value!r}")


def moment_write(days: float, kind: str, pattern: str) -> dict[str, Any]:
    """A date is a number with a format. Without it, a spreadsheet would show the number."""
    return {
        "userEnteredValue": {"numberValue": days},
        "userEnteredFormat": {"numberFormat": {"type": kind, "pattern": pattern}},
    }
