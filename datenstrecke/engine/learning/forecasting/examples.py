"""What a model for all series learns from: what was known at some step, and the value that came some steps later."""

from dataclasses import dataclass
from typing import Any

import polars as pl

from datenstrecke.engine.learning.columns import Preparation
from datenstrecke.engine.learning.forecasting.calendars import calendar_build
from datenstrecke.engine.learning.forecasting.panel import Panel

MOST = 200_000
"""More examples make learning slower and the model hardly better."""
VALUE = "__value"
"""The column with what an example is about, measured by the level and the spread of its series."""


@dataclass(frozen=True)
class Examples:
    table: pl.DataFrame
    """A row for each example, with the columns that the estimator learns from."""
    level: Any
    """The usual value of the series at that time."""
    spread: Any
    """How far its values are usually away from it."""
    counted: list[str]
    """The columns that count something of the calendar. For a weighted sum each of their values is a category."""

    def prepared(self, *, scaled: bool) -> dict[str, Preparation]:
        """How the columns become numbers for an estimator."""
        return dict.fromkeys(self.counted, Preparation(kind="category")) if scaled else {}


def rolling(values: Any, width: int) -> tuple[Any, Any]:
    """The mean and the standard deviation of so many steps up to each one, of those that have a value."""
    import numpy as np

    known = ~np.isnan(values)
    # Around their own middle the sums stay small, so the squares keep their digits.
    middle = np.divide(np.where(known, values, 0).sum(1), np.maximum(known.sum(1), 1))[:, None]
    centred = np.where(known, values - middle, 0)

    def summed(of: Any) -> Any:
        total = np.cumsum(of, axis=1, dtype=float)
        before = np.zeros_like(total)
        before[:, width:] = total[:, :-width]
        return total - before

    count = summed(known)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(count > 0, summed(centred) / count, np.nan)
        square = np.where(count > 1, summed(centred**2) / count - mean**2, np.nan)
    return mean + middle, np.sqrt(np.maximum(square, 0))


def examples_build(panel: Panel, lines: Any, origins: Any, steps: Any) -> Examples:
    """What is known at `origins` about the value that comes `steps` later. The three have one entry per example."""
    import numpy as np

    timeline, values = panel.timeline, panel.values
    aims = origins + steps

    def pick(at: Any) -> Any:
        found = values[lines, np.maximum(at, 0)]
        return np.where((at >= 0) & (at <= origins), found, np.nan)

    means = {width: rolling(values, width) for width in timeline.windows}
    level = np.nan_to_num(means[timeline.windows[0]][0][lines, origins])
    # A few values that happen to be alike would make everything after them look enormous.
    whole = rolling(values, panel.length)[1][lines, panel.origin]
    spread = np.fmax(means[timeline.windows[-1]][1][lines, origins], 0.3 * whole)
    # A series that never moved has no spread of its own.
    spread = np.where(np.nan_to_num(spread) > 1e-9, spread, np.maximum(np.abs(level), 1))

    def measured(found: Any) -> Any:
        return (found - level) / spread

    name, columns = timeline.target, {"steps ahead": steps.astype(float)}
    for lag in timeline.lags:
        columns[f"{name} (last)" if lag == 1 else f"{name} (last but {lag - 1})"] = measured(pick(origins - lag + 1))
    for season in [timeline.season, *timeline.seasons]:
        if season > 1:
            # The newest one whose value is known already.
            back = np.ceil(steps / season).astype(int)
            columns[f"{name} (a season of {season} before)"] = measured(pick(aims - back * season))
            columns[f"{name} (2 seasons of {season} before)"] = measured(pick(aims - (back + 1) * season))
    for width, (mean, deviation) in means.items():
        columns[f"{name} (mean of {width})"] = measured(mean[lines, origins])
        columns[f"{name} (spread of {width})"] = deviation[lines, origins] / spread
    calendar = calendar_build(timeline, panel.times)
    table = pl.DataFrame(columns).fill_nan(None)
    # The number of a shop is a name and no amount.
    named = panel.gather(lines, aims).select(pl.col(timeline.series).cast(pl.String), *timeline.known)
    parts = [table, calendar[aims], named]
    if timeline.observed:
        latest = panel.gather(lines, origins).select(timeline.observed)
        parts.append(latest.rename({column: f"{column} (last)" for column in timeline.observed}))
    counted = [column for column in calendar.columns if "(holidays" not in column]
    return Examples(pl.concat(parts, how="horizontal"), level, spread, counted)


def examples_known(panel: Panel, seed: int) -> Examples:
    """The examples whose value is known, or some of them when there are very many."""
    import numpy as np

    timeline, known = panel.timeline, ~np.isnan(panel.values[:, : panel.origin + 1])
    at = np.arange(panel.origin + 1)
    # The level of a series is that of a whole season, as far as the history is long enough to wait for it.
    warm = timeline.windows[0] if len(at) >= 3 * timeline.windows[0] + timeline.ahead else 1
    first = known.argmax(axis=1) + warm
    # So many steps of the horizon lie between an origin and the last known value.
    room = np.clip(panel.origin - at - timeline.gap, 0, timeline.horizon)
    counts = np.where((at[None, :] >= first[:, None]) & known.any(axis=1)[:, None], room[None, :], 0).reshape(-1)
    ends = np.cumsum(counts)
    total = int(ends[-1])
    chosen = np.arange(total)
    if total > MOST:
        chosen = np.sort(np.random.default_rng(seed).choice(total, MOST, replace=False))
    places = np.searchsorted(ends, chosen, side="right")
    steps = timeline.gap + 1 + chosen - (ends[places] - counts[places])
    lines, origins = np.divmod(places, len(at))
    kept = panel.real[lines, origins + steps]
    lines, origins, steps = lines[kept], origins[kept], steps[kept]
    found = examples_build(panel, lines, origins, steps)
    value = (panel.values[lines, origins + steps] - found.level) / found.spread
    return Examples(found.table.with_columns(pl.Series(VALUE, value)), found.level, found.spread, found.counted)
