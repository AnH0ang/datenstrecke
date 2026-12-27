from collections.abc import Sequence
from typing import Literal

import polars as pl

from datenstrecke.engine.functions.distance import RADIUS, Unit, distance
from datenstrecke.engine.functions.pairs import Kept, pairs_join


def join_near(
    frame: pl.LazyFrame,
    other: pl.LazyFrame,
    *,
    at: Sequence[str],
    to: Sequence[str],
    within: float | None = None,
    unit: Unit = "km",
    keep: Literal["nearest", "all"] = "nearest",
    how: Kept = "left",
    into: str = "distance",
    suffix: str = "_right",
) -> pl.LazyFrame:
    """Join by distance. `at` and `to` are the columns of latitude and longitude on the two sides."""
    rows, others = frame.with_row_index("__row"), other.with_row_index("__other")
    left = rows.select("__row", *(pl.col(name).alias(new) for name, new in zip(at, ("__y", "__x"), strict=True)))
    right = others.select("__other", *(pl.col(name).alias(new) for name, new in zip(to, ("__v", "__u"), strict=True)))
    left, right = left.drop_nulls(), right.drop_nulls()
    x, y, u, v = (pl.col(name) for name in ("__x", "__y", "__u", "__v"))
    if within is None:
        pairs = left.join(right, how="cross")
    else:
        # What is farther away to the north or south alone is left out before any distance is computed.
        band = pl.lit(within / RADIUS[unit]).degrees() * 1.001
        pairs = left.join_where(right, v >= y - band, v <= y + band)
    pairs = pairs.select("__row", "__other", distance(y, x, v, u, unit).alias(into))
    if within is not None:
        pairs = pairs.filter(pl.col(into) <= within)
    if keep == "nearest":
        pairs = pairs.sort(into, "__other").unique("__row", keep="first", maintain_order=True)
    return pairs_join(rows, others, pairs, how, suffix)
