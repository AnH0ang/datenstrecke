"""How far a forecast can be off, learned from the backtests."""

import polars as pl

from datenstrecke.engine.learning.interval import ENDS, Interval

STEP, SCALE, LEAST = "__step", "__scale", "__least"
"""What a forecast says about itself: how many steps ahead it is, how much its series changes from one season to the
next, and the least that it can be."""


def range_learn(level: float, rows: pl.DataFrame, target: str) -> Interval:
    """The range by the number of steps ahead, as a multiple of what each series usually changes."""
    import numpy as np

    errors = (rows[target] - rows["prediction"]) / rows[SCALE]
    found = Interval.learn_errors(level, rows[STEP].to_numpy(), errors.to_numpy())
    # What lies further ahead is never more certain, even if a few errors happened to be small.
    low, high = np.minimum.accumulate(found.low), np.maximum.accumulate(found.high)
    return found.model_copy(update={"low": low.tolist(), "high": high.tolist()})


def range_add(rows: pl.DataFrame, interval: Interval) -> pl.DataFrame:
    """Both ends of the range for each forecast."""
    below, above = (pl.Series(values) for values in interval.offsets(rows[STEP].to_numpy()))
    said, scale = pl.col("prediction"), pl.col(SCALE)
    ends = [pl.max_horizontal(said + below * scale, LEAST), said + above * scale]
    return rows.with_columns(end.alias(name) for name, end in zip(ENDS, ends, strict=True))
