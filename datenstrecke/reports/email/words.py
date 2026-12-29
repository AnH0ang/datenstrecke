"""Numbers and values as the Studio writes them. Its own words are in `shared/lib/format.ts` and `model/listing.ts`."""

import re
from datetime import datetime
from decimal import ROUND_HALF_UP, Context, Decimal
from typing import Any

from datenstrecke.explorations.types.listing import TotalAnswer
from datenstrecke.reports.reading import Column

NOTHING = "–"
NUMERIC = re.compile(r"U?Int|Float|Decimal")
WORDS = {
    "mean": "mean {}",
    "median": "median {}",
    "min": "min {}",
    "max": "max {}",
    "count": "{} rows",
    "distinct": "{} different",
}


def figure(value: float | Decimal) -> str:
    """A number with as many digits as help to read it."""
    number = Decimal(str(value))
    if not number.is_finite():
        return NOTHING
    if number != number.to_integral_value():
        digits = max(4, number.adjusted() + 1)
        number = Context(prec=digits, rounding=ROUND_HALF_UP).plus(number)
    return f"{number.normalize():,f}"


def percent(part: float) -> str:
    if part and abs(part) < 0.001:
        return "< 0.1%" if part > 0 else "> -0.1%"
    return f"{part * 100:,.1f}%"


def numeric(column: Column) -> bool:
    return bool(NUMERIC.match(column.type))


def cell_text(value: Any, column: Column) -> str:
    """What stands in a cell of a table: the value, or its share of the total."""
    if value is None:
        return NOTHING
    if column.whole is not None:
        return percent(float(value) / column.whole) if column.whole else NOTHING
    # A decimal comes as a text, so that no digit is lost on the way.
    return re.sub(r"^(\d{4}-\d\d-\d\d)T", r"\1 ", value) if isinstance(value, str) else plain(value)


def plain(value: Any) -> str:
    match value:
        case None:
            return "null"
        case bool():
            return str(value).lower()
        case int() | float():
            return figure(value)
        case list():
            return ", ".join(map(plain, value))
        case dict():
            return " ".join(map(plain, value.values()))
    return str(value)


def total_text(total: TotalAnswer, column: Column) -> str:
    """A total in words. What is no sum says so, because it stands where people expect one."""
    if total.value is None:
        return NOTHING
    # A number of rows is no part of the values.
    counted = total.measure in ("count", "distinct")
    shown = figure(total.value) if counted else cell_text(total.value, column)
    return WORDS.get(total.measure, "{}").format(shown)


def place_label(place: Any, axis: str, step: float | None, every: str) -> str:
    """A place on the axis of a chart in words."""
    if axis == "time":
        return time_label(datetime.fromisoformat(str(place)), every)
    if not isinstance(place, int | float):
        return str(place)
    return f"{figure(place)} to {figure(place + step)}" if step else figure(place)


def time_label(at: datetime, every: str) -> str:
    match every:
        case "year":
            return f"{at.year}"
        case "quarter":
            return f"Q{(at.month + 2) // 3} {at.year}"
        case "month":
            return f"{at:%b %Y}"
        case "day" | "week":
            return f"{at.day} {at:%b %Y}"
        case "hour":
            return f"{at.day} {at:%b, %H:%M}"
    return f"{at.day} {at:%b %Y, %H:%M}"
