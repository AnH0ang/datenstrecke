"""The horizontal axis of a chart: which place on it a value belongs to."""

import math
from dataclasses import dataclass
from typing import Any, Literal

import polars as pl

from datenstrecke.core.exceptions import DefinitionError

type Every = Literal["auto", "hour", "day", "week", "month", "quarter", "year"]

SPANS: dict[str, tuple[str, float]] = {
    "hour": ("1h", 3_600),
    "day": ("1d", 86_400),
    "week": ("1w", 604_800),
    "month": ("1mo", 2_629_800),
    "quarter": ("1q", 7_889_400),
    "year": ("1y", 31_557_600),
}
"""How Polars writes a span of time, and about how many seconds it lasts."""
MOST = 2_000
"""Places that a chart can have."""


@dataclass(frozen=True)
class Axis:
    kind: Literal["category", "number", "time"]
    place: pl.Expr
    places: list[Any] | None = None
    """Every place in order, also one without rows. None for categories, which are ranked by what is measured."""
    step: float | None = None
    """How wide a place is, for numbers that are put into bins."""
    every: str = ""


def axis_of(frame: pl.LazyFrame, name: str, *, bins: int, every: Every, spaced: bool) -> Axis:
    """The axis for a column. Where it is `spaced`, equal distances on it mean equal differences."""
    dtype = frame.collect_schema()[name]
    if dtype == pl.Date or isinstance(dtype, pl.Datetime):
        return time_axis(frame, name, dtype, every)
    if dtype.is_numeric():
        return number_axis(frame, name, bins, spaced)
    return Axis("category", pl.col(name).cast(pl.String).fill_null("null"))


def number_axis(frame: pl.LazyFrame, name: str, bins: int, spaced: bool) -> Axis:
    values = pl.col(name).cast(pl.Float64).fill_nan(None)
    values = pl.when(values.is_finite()).then(values)
    single = frame.select(values.alias(name)).drop_nulls().unique().limit(bins + 1).collect()[name].sort()
    if len(single) <= 1 or (len(single) <= bins and not spaced):
        return Axis("number", values, single.to_list())
    low, high = frame.select(values.min().alias("low"), values.max().alias("high")).collect().row(0)
    if high - low < bins and len(single) <= bins and (single == single.floor()).all():
        # Few whole numbers, such as the stars of a review, have a place each.
        return Axis("number", values, [low + index for index in range(int(high - low) + 1)])
    step = round_step((high - low) / bins)
    first = math.floor(low / step)
    # The largest value belongs to the last bin, also when it lies on its end.
    count = max(math.ceil(high / step) - first, 1)
    # A start such as 0.30000000000000004 is written as 0.3.
    starts = [float(f"{(first + index) * step:.12g}") for index in range(count)]
    index = ((values / step).floor() - first).clip(0, count - 1).cast(pl.Int64)
    return Axis("number", index.replace_strict(dict(enumerate(starts)), return_dtype=pl.Float64), starts, step)


def round_step(width: float) -> float:
    """The closest width of the form 1, 2 or 5 times a power of ten."""
    power = 10 ** math.floor(math.log10(width))
    return min((factor * power for factor in (1, 2, 5, 10)), key=lambda step: abs(math.log(step / width)))


def time_axis(frame: pl.LazyFrame, name: str, dtype: pl.DataType, every: Every) -> Axis:
    column = pl.col(name)
    low, high = frame.select(column.min().alias("low"), column.max().alias("high")).collect().row(0)
    if low is None:
        return Axis("time", column, [])
    seconds = (high - low).total_seconds()
    chosen = next((span for span, (_, length) in SPANS.items() if seconds / length <= 60), "year")
    if every != "auto":
        chosen = every
    if dtype == pl.Date and chosen == "hour":
        chosen = "day"
    if seconds / SPANS[chosen][1] > MOST:
        raise DefinitionError(f"One place per {chosen} is more than {MOST:,}. Choose a longer time")
    place = column.dt.truncate(SPANS[chosen][0])
    start, end = frame.select(place.min().alias("start"), place.max().alias("end")).collect().row(0)
    between = pl.date_range if dtype == pl.Date else pl.datetime_range
    return Axis("time", place, between(start, end, SPANS[chosen][0], eager=True).to_list(), every=chosen)
