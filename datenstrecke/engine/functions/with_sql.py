from collections.abc import Mapping

import polars as pl

from datenstrecke.engine.expressions import quoted


def with_sql(frame: pl.LazyFrame, columns: Mapping[str, str]) -> pl.LazyFrame:
    """Add columns that are written in SQL, or replace them. Every expression reads the old values.

    Unlike `pl.sql_expr`, it knows the types of the columns, which `DATE_TRUNC` and a day compared with a text need.
    """
    if not columns:
        return frame
    # Computed beside the original columns first, so that expressions read the old values.
    new = {f"__new_{index}": name for index, name in enumerate(columns)}
    computed = [f"({columns[name]}) AS {quoted(key)}" for key, name in new.items()]
    return (
        frame.sql(f"SELECT *, {', '.join(computed)} FROM self")
        .with_columns(pl.col(key).alias(name) for key, name in new.items())
        .drop(list(new))
    )
