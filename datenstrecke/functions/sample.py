from collections.abc import Sequence
from random import Random

import polars as pl


def sample(
    frame: pl.LazyFrame,
    *,
    rows: int | None = None,
    fraction: float | None = None,
    by: Sequence[str] = (),
    seed: int = 0,
) -> pl.LazyFrame:
    """A number or a share of the rows, chosen at random, in their order. With `by`, as many of every group."""

    def draw(index: pl.Series) -> pl.Series:
        # Python promises the same numbers for a seed in every version, and Polars does not.
        random = Random(seed)
        return pl.Series([random.random() for _ in range(index.len())], dtype=pl.Float64)

    place = pl.col("__draw").rank("ordinal")
    size = (pl.len() * fraction).round() if fraction is not None else pl.lit(rows)
    inside = place <= size
    return (
        frame.with_row_index("__draw")
        .with_columns(pl.col("__draw").map_batches(draw, return_dtype=pl.Float64))
        .filter(inside.over(by) if by else inside)
        .drop("__draw")
    )
