from typing import Any

import polars as pl
from pydantic import Field

from datenstrecke.engine.checks.base import BaseCheck, Subject
from datenstrecke.engine.checks.bounds import Bounds, Verdict, figure
from datenstrecke.engine.family import BaseSpec, unset


class DriftBound(BaseSpec):
    against: str = Field(description="A model, for its training data, a dataset, or `previous`")
    max_psi: float = Field(default=0.2, gt=0)
    columns: list[str] = Field(default=[], description="Empty means every column both sides have, without free text")
    warn: float | None = Field(
        default=None, exclude_if=unset, gt=0, description="A smaller PSI, from which it only warns"
    )


class Drift(BaseCheck):
    drift: DriftBound = Field(description="A distribution stays close to a reference")

    def reference(self) -> str:
        return self.drift.against

    def bounds(self) -> Bounds:
        return Bounds(max=self.drift.max_psi, warn_max=self.drift.warn)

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
        if not self.drift.columns:
            free = texts_free(reference, columns)
            columns = [name for name in columns if name not in free]
        if not columns:
            return Verdict("passed", "no shared column to compare")
        score, worst = max((psi(reference, subject.frame, column), column) for column in columns)
        return self.bounds().judge(score, lambda text: f"{worst} has PSI {text}", figure)


def texts_free(reference: pl.LazyFrame, columns: list[str]) -> set[str]:
    """The texts of which hardly two are alike. Every new row has a value there that the reference does not know."""
    schema = reference.collect_schema()
    texts = [name for name in columns if schema[name] == pl.String]
    if not texts:
        return set()
    counts = reference.select(pl.col(texts).n_unique(), pl.len().alias("__rows")).collect().row(0, named=True)
    return {name for name in texts if counts["__rows"] >= 100 and counts[name] > counts["__rows"] / 2}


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
