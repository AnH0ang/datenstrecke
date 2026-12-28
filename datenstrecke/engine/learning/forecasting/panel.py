"""Rows at regular steps of time, which is what every way to forecast starts from."""

from dataclasses import dataclass, replace
from functools import cached_property
from typing import Any

import polars as pl

from datenstrecke.engine.errors import StepError
from datenstrecke.engine.learning.forecasting.timeline import Timeline

START = "__start"
"""The column with the start of the step that a row belongs to."""
REAL = "__real"
"""Whether the value of a place stood in the rows, or was made up to fill a gap."""
LARGEST = 50_000_000
"""How many places a panel may have."""


@dataclass(frozen=True)
class Panel:
    """One place for each series and step, also for steps without a row.

    The places follow each other in time, one series after the other. So the place of a step is `line * length + step`.
    """

    timeline: Timeline
    rows: pl.DataFrame
    """A row for each place, with the columns of the input."""
    keys: pl.DataFrame
    """The values that name each series. Without columns when there is only one."""
    length: int
    """How many steps there are, those to come included."""
    origin: int
    """The last step whose target is known. Nothing that forecasts looks at a target behind it."""
    missing: int = 0
    """How many steps had no value of their own."""

    @cached_property
    def values(self) -> Any:
        """The target by series and step. Everything after the origin is unknown."""
        import numpy as np

        found = self.rows[self.timeline.target].to_numpy(writable=True).reshape(-1, self.length)
        found[:, self.origin + 1 :] = np.nan
        return found

    @cached_property
    def real(self) -> Any:
        """Where a value can be learned from and measured on."""
        found = self.rows[REAL].to_numpy(writable=True).reshape(-1, self.length)
        found[:, self.origin + 1 :] = False
        return found

    @property
    def times(self) -> pl.Series:
        return self.rows[self.timeline.time].head(self.length)

    @cached_property
    def alive(self) -> Any:
        """The lines of the series that have a value already."""
        import numpy as np

        return np.flatnonzero(~np.isnan(self.values).all(axis=1))

    def at(self, origin: int) -> "Panel":
        """The same as it was known at an earlier step."""
        return replace(self, origin=origin)

    def over(self, rows: pl.DataFrame) -> "Panel":
        """The same steps with other values."""
        return replace(self, rows=rows)

    def only(self, line: int) -> "Panel":
        """A single one of the series."""
        rows, keys = self.rows.slice(line * self.length, self.length), self.keys.slice(line, 1)
        return replace(self, rows=rows, keys=keys)

    def gather(self, lines: Any, steps: Any) -> pl.DataFrame:
        """The rows of some places."""
        return self.rows[lines * self.length + steps]


def panel_build(timeline: Timeline, rows: pl.DataFrame) -> Panel:
    """Bring rows to regular steps. The timeline knows its step already.

    Rows after the last value of the target are steps to come. They hold what is known in advance.
    """
    time, target, keys, pace = timeline.time, timeline.target, timeline.series, timeline.pace
    dtype = rows.schema[time]
    rows = rows.drop_nulls(time).with_columns(pl.col(target).cast(pl.Float64).fill_nan(None))
    rows = steps_single(timeline, rows.with_columns(pl.col(time).dt.truncate(pace.times(1)).alias(START)))
    past = rows.drop_nulls(target)[START]
    if past.is_empty():
        raise StepError(f"No row has a value in {target}")
    first, last = past.min(), past.max()
    ahead = pl.select(pl.lit(last, dtype).dt.offset_by(pace.times(timeline.ahead))).item()
    ranges = pl.date_range if dtype == pl.Date else pl.datetime_range
    # Rows can lead further into the future than the forecast does.
    final = max(ahead, rows[START].max())  # type: ignore[type-var]
    axis = ranges(first, final, pace.times(1), eager=True).cast(dtype).alias(START)  # type: ignore[arg-type]
    lines = rows.select(keys).unique().sort(keys, nulls_last=True)
    if max(lines.height, 1) * len(axis) > LARGEST:
        message = f"{lines.height:,} series with {pace.said(len(axis))} each are too many"
        raise StepError(f"{message}. Choose a longer step, or fewer series")
    places = lines.join(axis.to_frame(), how="cross") if keys else axis.to_frame()
    rows = places.join(rows.drop(time), on=[*keys, START], how="left", nulls_equal=True, maintain_order="left")
    origin = int((axis <= last).sum()) - 1
    known = pl.col(START) <= last
    value = pl.col(target)
    begun = value.is_not_null().cum_max()
    begun = (begun.over(keys) if keys else begun) & known
    # No row can mean that nothing was sold. Then the zero is as true as any other value.
    real = begun if timeline.missing == "zero" else value.is_not_null()
    missing = rows.select((begun & value.is_null()).sum()).item()
    filled = pl.when(begun).then(filling(value, timeline))
    label = pl.col(START).dt.offset_by(timeline.shift) if timeline.shift not in ("", "end") else pl.col(START)
    if timeline.shift == "end":
        label = pl.col(START).dt.offset_by(pace.times(1)).dt.offset_by("-1d")
    rows = rows.with_columns(real.alias(REAL), filled.alias(target), label.cast(dtype).alias(time)).drop(START)
    return Panel(timeline, rows, lines, len(axis), origin, missing)


def steps_single(timeline: Timeline, rows: pl.DataFrame) -> pl.DataFrame:
    """One row for each series and step."""
    keys = [*timeline.series, START]
    twice = rows.group_by(keys).len().filter(pl.col("len") > 1)
    if twice.is_empty():
        return rows
    if timeline.aggregate is None:
        found = twice.sort(keys).row(0, named=True)
        named = "".join(f" of {name} {found[name]}" for name in timeline.series)
        advice = "Say in `aggregate` how they become one" + (
            "" if timeline.series else ", or name the columns that tell the series apart in `series`"
        )
        raise StepError(f"{found['len']} rows{named} belong to the {timeline.pace.word} {found[START]}. {advice}")
    others = [name for name in rows.columns if name not in (*keys, timeline.target)]
    combined = [
        pl.col(name).mean() if rows.schema[name].is_numeric() else pl.col(name).drop_nulls().first() for name in others
    ]
    value = pl.col(timeline.target)
    # The sum of nothing is no zero: these steps may be the ones to come.
    whole = pl.when(value.count() > 0).then(getattr(value.drop_nulls(), timeline.aggregate)())
    return rows.sort(timeline.time, maintain_order=True).group_by(keys, maintain_order=True).agg(whole, *combined)


def filling(value: pl.Expr, timeline: Timeline) -> pl.Expr:
    """What a step without a value gets."""
    match timeline.missing:
        case "linear":
            found = value.interpolate().forward_fill()
        case "last":
            found = value.forward_fill()
        case "zero":
            return value.fill_null(0)
        case "empty":
            return value
    return found.over(timeline.series) if timeline.series else found
