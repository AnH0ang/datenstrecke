"""The values of a column on both sides, as bars that stand beside each other."""

import math
from datetime import UTC, datetime

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.drift.measures import shares
from datenstrecke.engine.drift.values import Kind, Sides

BARS = 16
FEW = 12
"""So many different values get a bar each. Of more categories, the rarest are counted together."""
EMPTY, OTHERS = "(empty)", "(others)"
DAY = 86_400_000_000


class Bar(BaseModel):
    """A part of the values, with the share of the rows that it has on each side."""

    label: str
    """Short enough for an axis. A range is called by its start."""
    title: str
    before: float
    after: float


class Distribution(BaseModel):
    kind: Kind
    """Of a free text it is the length that is compared."""
    bars: list[Bar]


def distribution(reference: pl.LazyFrame, frame: pl.LazyFrame, column: str) -> Distribution:
    sides, value = Sides.of(reference, frame, column), pl.col("value")
    known = pl.concat([sides.before, sides.after]).drop_nulls()
    if not sides.ordered:
        found = categories(spread(sides, value))
    elif known.select(value.n_unique()).collect().item() <= FEW:
        parts = spread(sides, value)
        numbers = sorted(at for at in parts if isinstance(at, float))
        found = {day_written(at, DAY) if sides.kind == "time" else f"{at:.6g}": parts[at] for at in numbers}
        found |= {EMPTY: parts[None]} if None in parts else {}
    else:
        return Distribution(kind=sides.kind, bars=ranges(sides, known))
    bars = [Bar(label=name, title=name, before=before, after=after) for name, (before, after) in found.items()]
    return Distribution(kind=sides.kind, bars=bars)


def spread(sides: Sides, bucket: pl.Expr) -> dict[float | str | None, tuple[float, float]]:
    """The shares of both sides by bucket."""
    found = shares(*(side.select(bucket.alias("bucket")) for side in (sides.before, sides.after)))
    return {at: (before, after) for at, before, after in found.select("bucket", "before", "after").iter_rows()}


def categories(found: dict[float | str | None, tuple[float, float]]) -> dict[str, tuple[float, float]]:
    """The most frequent values first, then all others, and the rows without a value."""
    empty = found.pop(None, None)
    ranked = sorted(found.items(), key=lambda item: (-max(item[1]), str(item[0])))
    named = {str(at): both for at, both in ranked[:FEW]}
    rest = [both for _, both in ranked[FEW:]]
    if rest:
        named[OTHERS] = (sum(before for before, _ in rest), sum(after for _, after in rest))
    return named | ({EMPTY: empty} if empty else {})


def ranges(sides: Sides, known: pl.LazyFrame) -> list[Bar]:
    """Parts of equal width. What lies far out stays in the outer ones, or it would press the rest flat."""
    value = pl.col("value")
    ends = [
        side.select(value.quantile(0.01).alias("low"), value.quantile(0.99).alias("high")).collect().row(0)
        for side in (sides.before.filter(value.is_finite()), sides.after.filter(value.is_finite()))
    ]
    low = min(start for start, _ in ends if start is not None)
    high = max(end for _, end in ends if end is not None)
    if low == high:
        low, high = (
            known.filter(value.is_finite()).select(value.min().alias("a"), value.max().alias("b")).collect().row(0)
        )
    width = (high - low) / BARS
    found = spread(sides, ((value - low) / width).clip(0, BARS - 1).floor())
    write = day_written if sides.kind == "time" else number_written
    starts = [write(low + place * width, width) for place in range(BARS)]
    titles = [
        f"up to {starts[1]}",
        *(f"{starts[place]} to {starts[place + 1]}" for place in range(1, BARS - 1)),
        f"{starts[-1]} and more",
    ]
    bars = [
        Bar(label=starts[place], title=titles[place], before=both[0], after=both[1])
        for place in range(BARS)
        for both in [found.get(place, (0.0, 0.0))]
    ]
    empty = found.get(None)
    return [*bars, Bar(label=EMPTY, title=EMPTY, before=empty[0], after=empty[1])] if empty else bars


def day_written(value: float, step: float) -> str:
    return datetime.fromtimestamp(value / 1e6, UTC).strftime("%Y-%m-%d" if step >= DAY else "%Y-%m-%d %H:%M")


def number_written(value: float, step: float) -> str:
    """A value with as many digits as tell it from the next one."""
    digits = max(1 - math.floor(math.log10(step)), 0)
    text = f"{value:.{digits}f}"
    return f"{float(text):g}" if digits else text
