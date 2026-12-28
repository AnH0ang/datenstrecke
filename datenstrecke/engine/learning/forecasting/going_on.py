"""The next steps of the series in some rows, for a transform, a step or a notebook."""

from typing import TYPE_CHECKING

import polars as pl

from datenstrecke.engine.errors import StepError
from datenstrecke.engine.learning.forecasting.known import known_complete
from datenstrecke.engine.learning.forecasting.panel import REAL, panel_build
from datenstrecke.engine.learning.forecasting.predicting import forecast_make
from datenstrecke.engine.learning.forecasting.timeline import Timeline
from datenstrecke.engine.learning.interval import ENDS

if TYPE_CHECKING:
    from datenstrecke.engine.learning.model import Model


def series_forecast(
    model: "Model", rows: pl.DataFrame, future: pl.DataFrame | None, *, horizon: int | None, history: bool
) -> pl.DataFrame:
    timeline = model.timeline
    if timeline is None:
        raise StepError("Only a model of a train_forecast transform says how series go on")
    horizon = horizon or timeline.horizon
    if horizon > timeline.horizon:
        said = timeline.pace.said(timeline.horizon)
        raise StepError(f"The model learned to look {said} ahead, and not {horizon}. Train it with a longer horizon")
    needed = [*timeline.needed, timeline.target]
    if missing := [name for name in needed if name not in rows.columns]:
        raise StepError(f"The model needs the columns {', '.join(missing)}")
    rows = rows.select(needed)
    if future is not None:
        rows = future_join(timeline, rows, future)
    panel, _ = known_complete(panel_build(timeline, rows), horizon)
    keys, dtype = [*timeline.series, timeline.time], rows.schema[timeline.time]
    made = forecast_make(model, panel, horizon)
    made = made.select(*keys, *(name for name in ("prediction", *ENDS) if name in made.columns))
    if history:
        known = pl.when(REAL).then(timeline.target).alias(timeline.target)
        past = panel.rows.filter(pl.int_range(pl.len()) % panel.length <= panel.origin).select(*keys, known)
        made = pl.concat([past, made], how="diagonal")
    return made.with_columns(pl.col(timeline.time).cast(dtype)).sort(keys, nulls_last=True)


def future_join(timeline: Timeline, rows: pl.DataFrame, future: pl.DataFrame) -> pl.DataFrame:
    """The rows up to the last value of the target, and then those that say what is known about the steps to come."""
    if timeline.time not in future.columns:
        raise StepError(f"The input `future` has no column {timeline.time}")
    last = rows.drop_nulls(timeline.target)[timeline.time].max()
    future = future.with_columns(pl.col(timeline.time).cast(rows.schema[timeline.time]))
    # The weather of a day is the same for every shop, and a table of it need not name them.
    shared = [name for name in timeline.series if name in future.columns]
    if len(shared) < len(timeline.series):
        keys = rows.select(timeline.series).unique()
        future = keys.join(future, on=shared, nulls_equal=True) if shared else keys.join(future, how="cross")
    coming = [name for name in timeline.needed if name in future.columns]
    past = rows.filter(pl.col(timeline.time) <= last)
    ahead = future.filter(pl.col(timeline.time) > last).select(coming)
    return pl.concat([past, ahead], how="diagonal_relaxed")
