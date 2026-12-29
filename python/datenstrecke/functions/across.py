from typing import Any

import polars as pl


def quoted(name: str) -> str:
    """The name of a column as SQL."""
    return '"' + name.replace('"', '""') + '"'


def across(frame: pl.LazyFrame, columns: Any, expression: str, name: str = "{column}") -> pl.LazyFrame:
    """Compute one SQL expression for each of several columns. `{column}` stands for the column."""
    found = frame.select(columns).collect_schema().names()
    return frame.with_columns(
        pl.sql_expr(expression.replace("{column}", quoted(column))).alias(name.replace("{column}", column))
        for column in found
    )
