"""How each series goes on, seen from the origin of a panel."""

from typing import TYPE_CHECKING, Any

import polars as pl

from datenstrecke.engine.learning.columns import matrix
from datenstrecke.engine.learning.forecasting.examples import examples_build
from datenstrecke.engine.learning.forecasting.fitting import together
from datenstrecke.engine.learning.forecasting.panel import Panel
from datenstrecke.engine.learning.forecasting.ranges import LEAST, SCALE, STEP, range_add
from datenstrecke.engine.learning.forecasting.single import series_continue

if TYPE_CHECKING:
    from datenstrecke.engine.learning.model import Model

ORIGIN = "__origin"
"""The step from which a forecast was made."""


def scales_measure(panel: Panel) -> Any:
    """How far each series is from its value one season before, on average. Errors are compared with it.

    One that never changes from season to season is compared with its spread, and one that never changes with its size.
    """
    import numpy as np

    values, season = panel.values[panel.alive], panel.timeline.season

    def average(found: Any) -> Any:
        known = ~np.isnan(found)
        return np.where(known, found, 0).sum(1) / np.maximum(known.sum(1), 1)

    middle = average(values)
    spread = average(np.abs(values - middle[:, None]))
    usual = np.where(spread > 1e-9, spread, np.where(middle != 0, np.abs(middle), 1))
    apart = average(np.abs(values[:, season:] - values[:, :-season]))
    return np.where(apart > 1e-9 * usual, apart, usual)


def forecast_make(model: "Model", panel: Panel, horizon: int) -> pl.DataFrame:
    """The rows of the next steps with `prediction`, its range, and what the forecast says about itself."""
    import numpy as np

    recipe, timeline, alive = model.recipe, panel.timeline, panel.alive
    assert recipe
    lines = np.repeat(alive, horizon)
    ahead = np.tile(np.arange(timeline.gap + 1, timeline.gap + horizon + 1), len(alive))
    learned, found = together(recipe), np.zeros(len(lines))
    if learned:
        examples = examples_build(panel, lines, np.full(len(lines), panel.origin), ahead)
        said = np.asarray(model.estimator.predict(matrix(examples.table, examples.table.columns)), dtype=float)
        # What several members learned together is their average already.
        found += len(learned) * (said * examples.spread + examples.level)
    for member in recipe.members:
        if member not in learned:
            going = [
                series_continue(member.name, values, timeline.season, timeline.gap + horizon)[timeline.gap :]
                for values in panel.values[alive]
            ]
            found += np.concatenate(going)
    # What was never negative, such as a number of trips, will not be from now on.
    least = np.where(np.nan_to_num(panel.values[alive]).min(1) >= 0, 0.0, -np.inf).repeat(horizon)
    rows = panel.gather(lines, panel.origin + ahead).with_columns(
        pl.Series("prediction", np.maximum(found / len(recipe.members), least)),
        pl.Series(STEP, ahead),
        pl.Series(SCALE, scales_measure(panel).repeat(horizon)),
        pl.Series(LEAST, least),
        pl.lit(panel.origin).alias(ORIGIN),
    )
    return range_add(rows, model.interval) if model.interval else rows
