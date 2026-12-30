from collections.abc import Mapping, Sequence
from typing import Any, Literal

import polars as pl

from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.messages import column_missing

STEPS = {"minute": "1m", "hour": "1h", "day": "1d", "week": "1w", "month": "1mo", "quarter": "1q", "year": "1y"}


def resample(
    frame: pl.LazyFrame,
    column: str,
    *,
    every: Literal["minute", "hour", "day", "week", "month", "quarter", "year"],
    values: Mapping[str, Mapping[str, Any]],
    by: Sequence[str] = (),
) -> pl.LazyFrame:
    """One row for each step of time, from the first one to the last one of each group, without gaps.

    `values` says for each column how several rows of a step become one (`aggregate`), and what a step without a
    value gets (`fill`). The other columns are left out.
    """
    schema = frame.collect_schema()
    if column not in schema:
        raise DefinitionError(column_missing(column, schema))
    dtype = schema[column]
    if dtype not in (pl.Date, pl.Datetime):
        raise DefinitionError(f"{column} is {dtype}. Steps of time need a date or a time")
    if dtype == pl.Date and every in ("minute", "hour"):
        raise DefinitionError(f"{column} holds dates, so a day is the smallest step")
    step, keys = STEPS[every], [*by, column]
    rows = (
        frame.drop_nulls(column)
        .sort(column, maintain_order=True)
        .with_columns(pl.col(column).dt.truncate(step))
        .group_by(keys)
        .agg(getattr(pl.col(name), spec["aggregate"])() for name, spec in values.items())
    )
    ends = [pl.col(column).min().alias("__first"), pl.col(column).max().alias("__last")]
    spans = rows.group_by(by).agg(ends) if by else rows.select(ends)
    ranges = (pl.date_ranges if dtype == pl.Date else pl.datetime_ranges)("__first", "__last", step)
    steps = spans.select(*by, ranges.alias(column)).explode(column).drop_nulls(column).sort(keys)
    filled = [filling(pl.col(name), spec.get("fill"), by) for name, spec in values.items()]
    return steps.join(rows, on=keys, how="left", nulls_equal=True, maintain_order="left").with_columns(filled)


def filling(value: pl.Expr, how: Any, by: Sequence[str]) -> pl.Expr:
    if how is None:
        return value
    found = value.interpolate() if how == "linear" else value.fill_null(strategy=how)
    return found.over(by) if by else found
