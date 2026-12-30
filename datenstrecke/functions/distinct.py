import polars as pl

from datenstrecke.core.exceptions import StepError


def distinct(frame: pl.LazyFrame, column: str, most: int = 500) -> pl.Series:
    """The different values of a column, sorted, for a table that gets a column for each of them."""
    found = frame.select(pl.col(column).drop_nulls().unique().sort()).collect().to_series()
    if found.len() > most:
        raise StepError(f"{column} has {found.len():,} different values, and at most {most} can become columns")
    return found
