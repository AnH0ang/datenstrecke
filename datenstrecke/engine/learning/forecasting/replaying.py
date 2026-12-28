"""What a model would have forecast at earlier times, beside what came."""

from typing import TYPE_CHECKING

import polars as pl

from datenstrecke.engine.errors import StepError
from datenstrecke.engine.learning.forecasting.panel import REAL, Panel, panel_build
from datenstrecke.engine.learning.forecasting.predicting import forecast_make

if TYPE_CHECKING:
    from datenstrecke.engine.learning.model import Model

MOST = 12
"""More forecasts in a row take long and say nothing new."""


def origins_after(panel: Panel) -> list[int]:
    """The steps from which a stored model is asked, one horizon after the other since it stopped to learn.

    Without a newer value the only one left is the last horizon, which the model has seen.
    """
    timeline = panel.timeline
    learned = int((panel.times.cast(pl.Datetime("us")) <= timeline.until).sum()) - 1
    last = panel.origin - timeline.ahead
    # A few steps have to come before the first forecast.
    first = max(learned - timeline.gap, min(timeline.season, last))
    found = list(range(first, panel.origin - timeline.gap, timeline.horizon))
    return found[-MOST:] or [max(last, 0)]


def replay(model: "Model", rows: pl.DataFrame) -> pl.DataFrame:
    """A row for each forecast whose truth is in the rows."""
    assert model.timeline
    panel = panel_build(model.timeline, rows)
    if panel.origin < model.timeline.gap + 1:
        raise StepError(f"{model.timeline.pace.said(panel.origin + 1)} are too few to forecast anything from them")
    made = [forecast_make(model, panel.at(origin), model.timeline.horizon) for origin in origins_after(panel)]
    return truth_known(pl.concat(made))


def truth_known(made: pl.DataFrame) -> pl.DataFrame:
    """The forecasts of steps whose value is known by now. A value that only fills a gap is no truth."""
    return made.filter(REAL)
