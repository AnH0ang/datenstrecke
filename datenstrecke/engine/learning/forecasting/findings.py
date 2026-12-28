"""What is worth a second look after a forecast was trained."""

import numpy as np

from datenstrecke.engine.learning.contest import Entry
from datenstrecke.engine.learning.forecasting.fitting import together
from datenstrecke.engine.learning.forecasting.forecasters import BASELINES
from datenstrecke.engine.learning.forecasting.panel import Panel
from datenstrecke.engine.learning.judge import Judge
from datenstrecke.engine.learning.recipe import Recipe
from datenstrecke.engine.learning.warnings import Finding


def findings_collect(panel: Panel, recipe: Recipe, board: list[Entry], judge: Judge, *, alone: bool) -> list[Finding]:
    """`alone` says that a single backtest had to choose the algorithm and to measure it."""
    timeline, found = panel.timeline, []
    pace, alive = timeline.pace, panel.alive
    simple = min((entry for entry in board if entry.name in BASELINES), key=lambda entry: judge.rank(entry.metrics))
    own = next(entry for entry in board if entry.name == recipe.name)
    if recipe.name in BASELINES or judge.rank(own.metrics) >= judge.rank(simple.metrics):
        said = "last value" if simple.name == "naive" else "last season"
        message = (
            f"Nothing did better than to repeat the {said}. More history or columns that are known in advance help"
        )
        found.append(Finding(code="no_skill", message=message))
    if alone:
        message = (
            "The history is long enough for one backtest only. It chose the algorithm and measures it as well, so the "
            "metrics are a little too good"
        )
        found.append(Finding(code="one_backtest", message=message))
    share = panel.missing / max(len(alive) * (panel.origin + 1), 1)
    # Whoever takes them as zero knows that they are missing.
    if share > 0.05 and timeline.missing != "zero":
        ways = {"linear": "filled in a straight line", "last": "filled with the value before"}
        way = ways.get(timeline.missing, "left empty")
        message = f"{share:.0%} of the {pace.word}s have no value and were {way}. Look whether `every` is right"
        found.append(Finding(code="missing_steps", message=message))
    real = panel.real[alive]
    last = real.shape[1] - 1 - np.argmax(real[:, ::-1], axis=1)
    if ended := int((panel.origin - last > max(timeline.horizon, timeline.season)).sum()):
        message = (
            f"{ended} of {len(alive)} series have had no value for more than "
            f"{pace.said(max(timeline.horizon, timeline.season))}. Leave them out if they have ended"
        )
        found.append(Finding(code="ended_series", message=message))
    if short := int((real.sum(1) < timeline.ahead + timeline.season).sum()):
        message = (
            f"{short} of {len(alive)} series have fewer than {pace.said(timeline.ahead + timeline.season)} with a "
            "value, so their forecasts rest on what the others do"
        )
        found.append(Finding(code="short_series", message=message))
    columns = [*timeline.known, *timeline.observed, *(["the holidays"] if timeline.holidays else [])]
    if columns and not together(recipe):
        message = (
            f"The best algorithm looks at nothing but the series itself, so {', '.join(columns)} "
            f"{'does' if len(columns) == 1 and not timeline.holidays else 'do'} not count"
        )
        found.append(Finding(code="unused_columns", message=message))
    return found
