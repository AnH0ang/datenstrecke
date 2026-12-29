import polars as pl


def working_days(start: pl.Expr, end: pl.Expr) -> pl.Expr:
    """The days from Monday to Friday from one date to another. The first day counts, and the last one does not."""
    return pl.business_day_count(start.cast(pl.Date), end.cast(pl.Date)).cast(pl.Int64)
