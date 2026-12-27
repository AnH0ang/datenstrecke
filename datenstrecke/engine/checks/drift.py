from typing import Any, override

import polars as pl
from pydantic import Field

from datenstrecke.engine.checks.base import BaseCheck, Subject, Verdict
from datenstrecke.engine.family import BaseSpec


class DriftBound(BaseSpec):
    against: str = Field(description="A model, for its training data, a dataset, or `previous`")
    max_psi: float = Field(default=0.2, gt=0)
    columns: list[str] = Field(default=[], description="Empty means every column both sides have")


class Drift(BaseCheck):
    drift: DriftBound = Field(description="A distribution stays close to a reference")

    @override
    def reference(self) -> str:
        return self.drift.against

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        reference = subject.references.get(self.drift.against)
        if reference is None:
            return Verdict("passed", "nothing to compare with yet")
        before, after = reference.collect_schema(), subject.frame.collect_schema()
        columns = self.drift.columns or [
            name
            for name, dtype in after.items()
            if name in before and (dtype.is_numeric() or dtype in (pl.String, pl.Boolean, pl.Categorical, pl.Enum))
        ]
        if not columns:
            return Verdict("passed", "no shared column to compare")
        score, worst = max((psi(reference, subject.frame, column), column) for column in columns)
        return Verdict.of(score <= self.drift.max_psi, f"{worst} has PSI {score:.3f}", score)


def psi(reference: pl.LazyFrame, frame: pl.LazyFrame, column: str) -> float:
    """Population stability index. Nulls are a bucket of their own, and so is every new category."""
    bucket = pl.col(column).cast(pl.String)
    if reference.collect_schema()[column].is_numeric():
        # NaN counts as null, or it would land in the highest bucket.
        number = pl.col(column).cast(pl.Float64).fill_nan(None)
        deciles = reference.select(number.quantile(tenth / 10).alias(str(tenth)) for tenth in range(1, 10))
        breaks = sorted({value for value in deciles.collect().row(0) if value is not None})
        bucket = number.bin_intervals(breaks, labels=False, right_closed=True)
    before, after = (
        side.group_by(bucket.alias("bucket")).agg((pl.len() / side.select(pl.len()).collect().item()).alias(name))
        for side, name in ((reference, "before"), (frame, "after"))
    )
    shares = before.join(after, on="bucket", how="full", nulls_equal=True).select(
        pl.col("before", "after").fill_null(0).clip(lower_bound=1e-4)
    )
    return (
        shares.select(((pl.col("after") - pl.col("before")) * (pl.col("after") / pl.col("before")).log()).sum())
        .collect()
        .item()
    )
