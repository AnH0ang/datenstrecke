from datetime import date, datetime

import polars as pl


def moment_shown(value: date, dtype: pl.DataType) -> str:
    """A value of a date column as text, in the form that a field for dates takes: 2026-12-28 or 2026-12-28T09:30."""
    if dtype != pl.Date and isinstance(value, datetime):
        return value.replace(tzinfo=None).isoformat(timespec="minutes")
    return value.isoformat()[:10]


def shown(name: str, dtype: pl.DataType) -> pl.Expr:
    """A column as text, its dates in the same form."""
    column = pl.col(name)
    return column.dt.strftime("%Y-%m-%dT%H:%M") if isinstance(dtype, pl.Datetime) else column.cast(pl.String)
