"""The values of the steps to come, of columns that are known in advance."""

import polars as pl

from datenstrecke.engine.errors import StepError
from datenstrecke.engine.learning.forecasting.panel import Panel


def known_complete(panel: Panel, horizon: int, *, assume: bool = False) -> tuple[Panel, list[str]]:
    """The panel with a value of every known column for each step that is forecast.

    What never changes within a series, such as the size of a shop, goes on as it was. With `assume`, other columns
    repeat their last season, and their names are given back.
    """
    import numpy as np

    timeline, count = panel.timeline, panel.rows.height // panel.length
    place = pl.int_range(pl.len()) % panel.length
    first = panel.origin + timeline.gap + 1
    ahead = place.is_between(first, first + horizon - 1)
    lacking = [name for name in timeline.known if panel.rows.select((pl.col(name).is_null() & ahead).any()).item()]
    if not lacking:
        return panel, []
    past = panel.rows.filter(place <= panel.origin)
    different = [pl.col(name).drop_nulls().n_unique() for name in lacking]
    counts = past.group_by(timeline.series).agg(different) if timeline.series else past.select(different)
    changing = [name for name in lacking if (counts[name] > 1).any()]
    if changing and not assume:
        verb = "is" if len(changing) == 1 else "are"
        raise StepError(
            f"{', '.join(changing)} {verb} known in advance, so the forecast needs the values for the "
            f"{timeline.pace.said(horizon)} from {panel.times[first]} on. Add rows for them without a value in "
            f"{timeline.target}, or wire them to the input `future`"
        )
    # The place one season before, or two seasons for a step that is further ahead.
    steps = np.arange(panel.length)
    back = np.ceil(np.maximum(steps - panel.origin, 0) / timeline.season).astype(int) * timeline.season
    former = panel.gather(np.repeat(np.arange(count), panel.length), np.tile(np.maximum(steps - back, 0), count))
    rows = panel.rows
    for name in lacking:
        # The season before can have a gap itself.
        latest = pl.col(name).forward_fill()
        latest = latest.over(timeline.series) if timeline.series else latest
        value = pl.coalesce(name, former[name], latest)
        rows = rows.with_columns(pl.when(ahead).then(value).otherwise(pl.col(name)).alias(name))
    return panel.over(rows), changing
