from typing import TypedDict

import polars as pl


class Parts(TypedDict):
    valid: pl.LazyFrame
    rejected: pl.LazyFrame


def separate(trips: pl.LazyFrame, *, longest: int) -> Parts:
    """Tell trips that can be true from the ones that a broken clock recorded."""
    possible = pl.col("minutes").is_between(1, longest)
    return {"valid": trips.filter(possible), "rejected": trips.filter(~possible)}
