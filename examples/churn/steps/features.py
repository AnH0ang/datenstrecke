import polars as pl


def bin_recency(features: pl.LazyFrame, *, edges: list[int]) -> pl.LazyFrame:
    """Bucket days since the customer was last seen."""
    return features.with_columns(pl.col("days_since_seen").cut(edges).cast(pl.String).alias("recency_bucket"))
