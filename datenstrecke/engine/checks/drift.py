from typing import Any

import polars as pl
from pydantic import Field

from datenstrecke.engine.checks.base import Check, Subject, Verdict
from datenstrecke.engine.family import Strict

BINS = 10
FLOOR = 1e-4


class DriftBound(Strict):
    against: str = Field(description="A model, for its training data, a dataset, or `previous`")
    max_psi: float = Field(default=0.2, gt=0)
    columns: list[str] = Field(default=[], description="Empty means every column both sides have")


class Drift(Check):
    drift: DriftBound = Field(description="A distribution stays close to a reference")

    def reference(self) -> str:
        return self.drift.against

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        reference = subject.references.get(self.drift.against)
        if reference is None:
            return Verdict(True, "nothing to compare with yet")
        shared = [column for column in reference.collect_schema().names() if column in subject.schema]
        columns = self.drift.columns or [c for c in shared if comparable(subject.schema[c])]
        scores = {column: psi(reference, subject.frame, column) for column in columns}
        worst = max(scores, key=lambda column: scores[column], default="")
        if not worst:
            return Verdict(True, "no shared column to compare")
        return Verdict(scores[worst] <= self.drift.max_psi, f"{worst} has PSI {scores[worst]:.3f}", scores[worst])


def comparable(dtype: pl.DataType) -> bool:
    return dtype.is_numeric() or dtype in (pl.String, pl.Boolean, pl.Categorical, pl.Enum)


def shares(frame: pl.LazyFrame, bucket: pl.Expr) -> dict[Any, float]:
    counts = frame.select(bucket.alias("bucket")).group_by("bucket").len().collect()
    total = max(int(counts["len"].sum()), 1)
    return {row["bucket"]: row["len"] / total for row in counts.iter_rows(named=True)}


def psi(reference: pl.LazyFrame, frame: pl.LazyFrame, column: str) -> float:
    """Population stability index. Nulls are a bucket of their own, and so is every new category."""
    bucket = pl.col(column).cast(pl.String)
    if reference.collect_schema()[column].is_numeric():
        quantiles = [pl.col(column).quantile(i / BINS).alias(str(i)) for i in range(1, BINS)]
        breaks = sorted({value for value in reference.select(quantiles).collect().row(0) if value is not None})
        bucket = pl.col(column).cast(pl.Float64).cut(breaks).cast(pl.String)
    expected, actual = shares(reference, bucket), shares(frame, bucket)
    total = 0.0
    for key in expected.keys() | actual.keys():
        before, after = max(expected.get(key, 0.0), FLOOR), max(actual.get(key, 0.0), FLOOR)
        total += (after - before) * pl.select(pl.lit(after / before).log()).item()
    return total
