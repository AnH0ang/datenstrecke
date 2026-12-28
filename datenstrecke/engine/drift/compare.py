"""The drift of one column."""

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.drift.measures import (
    Measure,
    jensen_shannon,
    kolmogorov_smirnov,
    psi,
    shares,
    total_variation,
)
from datenstrecke.engine.drift.values import Sides

BUCKETS = 10


class ColumnDrift(BaseModel):
    """How far a column has moved, and how far it may."""

    name: str
    measure: Measure
    value: float
    max: float
    warn: float | None = None

    @property
    def status(self) -> str:
        """`passed`, `warned` or `failed`."""
        if self.value > self.max:
            return "failed"
        return "warned" if self.warn is not None and self.value > self.warn else "passed"

    @property
    def reach(self) -> float:
        """The part of its bound that a column has used up. It makes different measures comparable."""
        return self.value / self.max


def column_compare(
    reference: pl.LazyFrame, frame: pl.LazyFrame, column: str, measure: Measure = "psi"
) -> tuple[Measure, float]:
    """The measure that fits the column, and its value.

    A category has no order, so its shares are compared where a measure asks for one.
    """
    sides = Sides.of(reference, frame, column)
    if measure == "kolmogorov_smirnov" and sides.ordered:
        return measure, kolmogorov_smirnov(sides.before, sides.after)
    used: Measure = "total_variation" if measure == "kolmogorov_smirnov" else measure
    bucket = pl.col("value")
    if sides.ordered:
        deciles = sides.before.select(bucket.quantile(part / BUCKETS).alias(str(part)) for part in range(1, BUCKETS))
        breaks = sorted({value for value in deciles.collect().row(0) if value is not None})
        bucket = bucket.bin_intervals(breaks, labels=False, right_closed=True)
    spread = shares(*(side.select(bucket.alias("bucket")) for side in (sides.before, sides.after)))
    return used, {"psi": psi, "jensen_shannon": jensen_shannon, "total_variation": total_variation}[used](spread)
