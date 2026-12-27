from collections.abc import Sequence
from typing import Literal

import polars as pl

from datenstrecke.engine.functions.pairs import Kept, pairs_join


def join_fuzzy(
    frame: pl.LazyFrame,
    other: pl.LazyFrame,
    *,
    on: str,
    to: str,
    by: Sequence[str] = (),
    threshold: float = 0.5,
    keep: Literal["best", "all"] = "best",
    how: Kept = "left",
    into: str = "similarity",
    suffix: str = "_right",
) -> pl.LazyFrame:
    """Join texts that are written alike.

    Texts are cut into pieces of three letters. Their similarity is the share of the pieces that both have,
    from 0 to 1. Capitals, accents and punctuation do not count. Columns in `by` must be equal.
    """
    rows, others = frame.with_row_index("__row"), other.with_row_index("__other")
    # Texts that repeat are compared once.
    texts = rows.select(on, *by).unique(maintain_order=True).with_row_index("__text")
    left = pieces(texts.select("__text", *by, pl.col(on).alias("piece")), "__text")
    right = pieces(others.select("__other", *by, pl.col(to).alias("piece")), "__other")
    pairs = (
        left.join(right, on=["piece", *by], suffix="_other")
        .group_by("__text", "__other")
        .agg((2 * pl.len() / (pl.col("size").first() + pl.col("size_other").first())).alias(into))
        .filter(pl.col(into) >= threshold)
    )
    if keep == "best":
        pairs = pairs.sort(into, "__other", descending=[True, False]).unique(
            "__text", keep="first", maintain_order=True
        )
    found = rows.join(texts, on=[on, *by], nulls_equal=True).join(pairs, on="__text")
    return pairs_join(rows, others, found.select("__row", "__other", into), how, suffix)


def pieces(texts: pl.LazyFrame, key: str) -> pl.LazyFrame:
    """One row per text and piece, with how many pieces the text has. Each word starts and ends with a blank."""
    plain = pl.col("piece").str.to_lowercase().str.normalize("NFKD").str.replace_all(r"\p{M}", "")
    words = plain.str.replace_all(r"[^\p{L}\p{N}]+", " ").str.strip_chars().str.replace_all(" ", "  ")
    return (
        texts.with_columns(pl.concat_str(pl.lit("  "), words, pl.lit(" ")).alias("piece"))
        .with_columns(pl.int_ranges(0, pl.col("piece").str.len_chars() - 2).alias("start"))
        .explode("start")
        .with_columns(pl.col("piece").str.slice("start", 3))
        .filter(~pl.col("piece").str.ends_with("  "))
        .drop("start")
        .unique()
        .with_columns(pl.len().over(key).alias("size"))
    )
