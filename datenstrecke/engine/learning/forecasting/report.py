"""What a forecast is judged by, small enough for the manifest of a snapshot. The Studio draws it."""

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.learning.forecasting.known import known_complete
from datenstrecke.engine.learning.forecasting.measuring import forecast_measure
from datenstrecke.engine.learning.forecasting.paces import Step
from datenstrecke.engine.learning.forecasting.panel import Panel
from datenstrecke.engine.learning.forecasting.predicting import ORIGIN, forecast_make
from datenstrecke.engine.learning.forecasting.ranges import STEP, range_add
from datenstrecke.engine.learning.interval import ENDS
from datenstrecke.engine.learning.moments import shown
from datenstrecke.engine.learning.numbers import rounded

if TYPE_CHECKING:
    from datenstrecke.engine.learning.model import Model

LISTED = 200
"""How many series get metrics of their own, those with the largest values first."""
DRAWN = 30
POINTS = 25_000
"""How many series are drawn at most, and how many numbers that may take."""
SHOWN = 400
"""How many steps a picture has at most."""


class Window(BaseModel):
    """One backtest: a time in the past that was forecast from what had been known before it."""

    start: str
    end: str
    metrics: dict[str, float]
    choosing: bool = False
    """Whether the algorithms were compared here. The others give the metrics of the model."""


class StepScore(BaseModel):
    """How good the forecasts are that lie so many steps ahead."""

    step: int
    metrics: dict[str, float]


class SeriesScore(BaseModel):
    key: list[str]
    rows: int
    metrics: dict[str, float]


class Line(BaseModel):
    """One series. Each list has a value for every one of the times."""

    key: list[str]
    actual: list[float | None]
    predicted: list[float | None]
    low: list[float | None] = []
    high: list[float | None] = []


class Forecasting(BaseModel):
    time: str
    series: list[str]
    every: Step
    horizon: int
    gap: int
    season: int
    known: list[str] = []
    """The columns whose coming values somebody can plan."""
    level: float | None = None
    """The share of the cases that the range holds."""
    count: int
    """How many series there are."""
    missing: float = 0
    """The share of the steps that had no value."""
    windows: list[Window]
    steps: list[StepScore]
    scores: list[SeriesScore]
    times: list[str]
    ahead: int
    """The place in `times` at which the future begins."""
    lines: list[Line]
    assumed: list[str] = []
    """The known columns whose coming values nobody knew. The picture of the future repeats their last season."""


def forecasting_describe(
    model: "Model", panel: Panel, rows: pl.DataFrame, windows: Sequence[Window] = ()
) -> Forecasting:
    """`rows` are the forecasts whose truth is known. Without `windows`, they are cut where a new forecast begins."""
    timeline = panel.timeline

    width = -(-timeline.horizon // 60)
    parts = rows.with_columns(__part=(pl.col(STEP) - timeline.gap - 1) // width) if STEP in rows.columns else None
    whole, assumed = known_complete(panel, timeline.horizon, assume=True)
    coming = forecast_make(model, whole, timeline.horizon)
    # The metrics of a training say nothing about the range, because it was learned from these very errors.
    past = range_add(rows, model.interval) if model.interval and STEP in rows.columns else rows
    drawn = lines_draw(panel, pl.concat([past, coming], how="diagonal_relaxed"))
    return Forecasting(
        **timeline.model_dump(include={"time", "series", "every", "horizon", "gap", "season", "known"}),
        level=model.interval.level if model.interval else None,
        count=len(panel.alive),
        missing=rounded(panel.missing / max(len(panel.alive) * (panel.origin + 1), 1)),
        windows=list(windows) or windows_find(rows, panel),
        steps=[
            StepScore(
                step=timeline.gap + min((part + 1) * width, timeline.horizon),
                metrics=measured(some, timeline.target, timeline.series),
            )
            for (part,), some in sorted(parts.partition_by("__part", as_dict=True).items())
        ]
        if parts is not None
        else [],
        scores=scores_measure(panel, rows),
        assumed=assumed,
        **drawn,
    )


def windows_find(rows: pl.DataFrame, panel: Panel) -> list[Window]:
    parts = rows.partition_by(ORIGIN, maintain_order=True) if ORIGIN in rows.columns else [rows]
    return [window_measure(part, panel) for part in parts]


def window_measure(rows: pl.DataFrame, panel: Panel, *, choosing: bool = False) -> Window:
    timeline = panel.timeline
    ends = [pl.col(timeline.time).min().alias("start"), pl.col(timeline.time).max().alias("end")]
    dtype = rows.schema[timeline.time]
    found = rows.select(ends).select(shown(name, dtype).alias(name) for name in ("start", "end")).row(0, named=True)
    return Window(**found, choosing=choosing, metrics=measured(rows, timeline.target, timeline.series))


def measured(rows: pl.DataFrame, target: str, series: list[str]) -> dict[str, float]:
    return {name: rounded(value) for name, value in forecast_measure(rows, target, series).items()}


def key_said(row: dict[str, Any], series: list[str]) -> list[str]:
    return ["" if row[name] is None else str(row[name]) for name in series]


def scores_measure(panel: Panel, rows: pl.DataFrame) -> list[SeriesScore]:
    """The metrics of the largest series. A single one has those of the model."""
    timeline = panel.timeline
    if not timeline.series:
        return []
    parts = rows.partition_by(timeline.series, maintain_order=True)
    parts.sort(key=lambda part: -part[timeline.target].abs().sum())
    return [
        SeriesScore(
            key=key_said(part.row(0, named=True), timeline.series),
            rows=part.height,
            metrics=measured(part, timeline.target, []),
        )
        for part in parts[:LISTED]
    ]


def lines_draw(panel: Panel, made: pl.DataFrame, most: int = DRAWN) -> dict[str, Any]:
    """The last steps of the largest series with what was forecast for them and for the steps to come."""
    import numpy as np

    timeline, last = panel.timeline, panel.origin + panel.timeline.ahead
    begun = panel.rows.select(pl.col(timeline.time).head(panel.length)).with_row_index("__at")
    first = made.join(begun, on=timeline.time).select(pl.col("__at").min()).item()
    before = max(2 * timeline.horizon, 2 * timeline.season, 10)
    start = max(min(first, panel.origin) - before, last - SHOWN, 0)
    steps = np.arange(start, last + 1)
    sizes = np.nan_to_num(np.abs(panel.values[:, start:])).sum(1)
    most = max(min(most, POINTS // (4 * len(steps))), 1)
    lines = [line for line in np.argsort(-sizes, kind="stable") if line in set(panel.alive.tolist())][:most]
    names = [name for name in ("prediction", *ENDS) if name in made.columns]
    said = made.select(*timeline.series, timeline.time, *names)
    found = []
    for line in lines:
        places = panel.gather(np.full(len(steps), line), steps).select(*timeline.series, timeline.time)
        beside = places.join(
            said, on=[*timeline.series, timeline.time], how="left", nulls_equal=True, maintain_order="left"
        )
        values = {name: [None if value is None else rounded(value) for value in beside[name]] for name in names}
        actual = [None if np.isnan(value) else rounded(value) for value in panel.values[line, steps]]
        key = key_said(places.row(0, named=True), timeline.series)
        ends = {place: values[name] for place, name in zip(("low", "high"), ENDS, strict=True) if name in values}
        found.append(Line(key=key, actual=actual, predicted=values["prediction"], **ends))
    dtype = panel.rows.schema[timeline.time]
    times = panel.times[start : last + 1].to_frame().select(shown(timeline.time, dtype)).to_series().to_list()
    return {"times": times, "ahead": panel.origin + 1 - start, "lines": found}
