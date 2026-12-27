from typing import Literal

import polars as pl

type Kept = Literal["left", "inner"]


def pairs_join(rows: pl.LazyFrame, others: pl.LazyFrame, pairs: pl.LazyFrame, how: Kept, suffix: str) -> pl.LazyFrame:
    """Put two tables together by the pairs of `__row` and `__other` that belong to each other."""
    return (
        rows.join(pairs.sort("__row", "__other"), on="__row", how=how, maintain_order="left_right")
        .join(others, on="__other", how="left", suffix=suffix, maintain_order="left")
        .drop("__row", "__other")
    )
