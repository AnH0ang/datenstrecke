"""The numbers that say how far two distributions are apart. None of them depends on how many rows there are."""

import math
from typing import Literal

import polars as pl

type Measure = Literal["psi", "jensen_shannon", "kolmogorov_smirnov", "total_variation"]

PSI = 0.2
"""From this index on, people usually call a change significant."""
DISTANCE = 0.1
"""The same for the measures that lie between 0 and 1."""
NAMES: dict[Measure, str] = {
    "psi": "PSI",
    "jensen_shannon": "a Jensen-Shannon distance of",
    "kolmogorov_smirnov": "a Kolmogorov-Smirnov distance of",
    "total_variation": "a total variation of",
}


def shares(before: pl.LazyFrame, after: pl.LazyFrame) -> pl.DataFrame:
    """How the rows of both sides spread over the buckets, the column `bucket`. Null is a bucket like the others."""
    sides = [
        side.group_by("bucket").agg(pl.len().alias(name)).with_columns(pl.col(name) / pl.col(name).sum())
        for side, name in ((before, "before"), (after, "after"))
    ]
    joined = sides[0].join(sides[1], on="bucket", how="full", nulls_equal=True, coalesce=True)
    return joined.with_columns(pl.col("before", "after").fill_null(0)).collect()


def psi(spread: pl.DataFrame) -> float:
    """The population stability index. It has no upper end."""
    found = spread.select(pl.col("before", "after").clip(lower_bound=1e-4))
    change = (pl.col("after") - pl.col("before")) * (pl.col("after") / pl.col("before")).log()
    return found.select(change.sum()).item()


def jensen_shannon(spread: pl.DataFrame) -> float:
    """From 0 for the same to 1 for nothing in common. Also a rare value that is new counts a little."""

    def divergence(side: str) -> pl.Expr:
        # What has no rows on this side adds nothing.
        share = pl.col(side) * (pl.col(side) / ((pl.col("before") + pl.col("after")) / 2)).log(2)
        return share.fill_nan(0).sum()

    return math.sqrt(max(spread.select((divergence("before") + divergence("after")) / 2).item(), 0))


def total_variation(spread: pl.DataFrame) -> float:
    """The share of the rows that would have to change their bucket."""
    return spread.select((pl.col("after") - pl.col("before")).abs().sum() / 2).item()


def kolmogorov_smirnov(before: pl.LazyFrame, after: pl.LazyFrame) -> float:
    """The largest difference between the shares of the rows below any `value`. Null is smaller than every number."""
    counted = [
        side.group_by("value")
        .agg(pl.len().alias("rows"))
        .with_columns(change=sign * pl.col("rows") / pl.col("rows").sum())
        for side, sign in ((before, -1), (after, 1))
    ]
    steps = pl.concat(counted).group_by("value").agg(pl.col("change").sum()).sort("value", nulls_last=False)
    return steps.select(pl.col("change").cum_sum().abs().max()).collect().item() or 0.0
