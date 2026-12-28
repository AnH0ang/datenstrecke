"""What forecasts are measured by."""

from typing import Any

import polars as pl

from datenstrecke.engine.learning.forecasting.ranges import SCALE
from datenstrecke.engine.learning.interval import ENDS


def forecast_measure(rows: pl.DataFrame, target: str, series: list[str]) -> dict[str, float]:
    """The metrics over all rows. The first one compares every series with its own changes, so each counts the same."""
    truth, error = pl.col(target), pl.col("prediction") - pl.col(target)
    size = (pl.col("prediction").abs() + truth.abs()) / 2
    wanted: dict[str, Any] = {
        "rmse": (error**2).mean().sqrt(),
        "mae": error.abs().mean(),
        "smape": pl.when(size > 0).then(error.abs() / size).otherwise(0).mean(),
        "wape": pl.when(truth.abs().sum() > 0).then(error.abs().sum() / truth.abs().sum()),
        "mape": pl.when((truth != 0).all()).then((error / truth).abs().mean()),
    }
    if all(name in rows.columns for name in ENDS):
        low, high = map(pl.col, ENDS)
        wanted |= {"interval_coverage": truth.is_between(low, high).mean(), "interval_width": (high - low).mean()}
    found = rows.select(value.alias(name) for name, value in wanted.items()).row(0, named=True)
    # Predictions that were written down before do not know the past of their series.
    if SCALE in rows.columns:
        scaled = error.abs().mean() / pl.col(SCALE).mean()
        each = rows.group_by(series).agg(mase=scaled) if series else rows.select(mase=scaled)
        found["mase"] = each["mase"].mean()
    return {name: float(value) for name, value in found.items() if value is not None}
