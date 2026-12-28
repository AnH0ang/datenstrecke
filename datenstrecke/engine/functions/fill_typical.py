from collections.abc import Sequence
from typing import Any, Literal

import polars as pl


def fill_typical(
    frame: pl.LazyFrame, columns: Any, value: Literal["median", "mode"], *, by: Sequence[str] = (), suffix: str = ""
) -> pl.LazyFrame:
    """Fill nulls with the median or with the most frequent value, of the whole table or of the group in `by`.

    Each column keeps its type. Of several values that are equally frequent, the smallest one counts.
    """

    def filled(name: str, dtype: pl.DataType) -> pl.Expr:
        known = pl.col(name).drop_nulls()
        found = known.median() if value == "median" else known.mode().sort().first()
        return pl.col(name).fill_null((found.over(by) if by else found).cast(dtype)).alias(name + suffix)

    return frame.with_columns(filled(*item) for item in frame.select(columns).collect_schema().items())
