from typing import Literal

import polars as pl

type Kept = Literal["left", "inner"]


def pairs_number(frame: pl.LazyFrame, other: pl.LazyFrame) -> tuple[pl.LazyFrame, pl.LazyFrame]:
    """Both tables with the numbers of their rows, as `__row` and `__other`.

    The numbers have one name at first. Polars reads a file that is on both sides only once, and loses the second name.
    """
    return frame.with_row_index("__row"), other.with_row_index("__row").rename({"__row": "__other"})


def pairs_join(rows: pl.LazyFrame, others: pl.LazyFrame, pairs: pl.LazyFrame, how: Kept, suffix: str) -> pl.LazyFrame:
    """Put two tables together by the pairs of `__row` and `__other` that belong to each other."""
    return (
        rows.join(pairs.sort("__row", "__other"), on="__row", how=how, maintain_order="left_right")
        .join(others, on="__other", how="left", suffix=suffix, maintain_order="left")
        .drop("__row", "__other")
    )
