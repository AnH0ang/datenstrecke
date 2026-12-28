from typing import Any

import polars as pl
from polars.exceptions import PolarsError

from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.expressions import quoted
from datenstrecke.engine.functions.with_sql import with_sql


def across(frame: pl.LazyFrame, columns: Any, expression: str, name: str = "{column}") -> pl.LazyFrame:
    """Compute one SQL expression for each of several columns. `{column}` stands for the column."""
    found = frame.select(columns).collect_schema().names()
    wanted = {name.replace("{column}", column): expression.replace("{column}", quoted(column)) for column in found}
    if len(wanted) < len(found):
        raise DefinitionError(f"{name} would be the name of {len(found)} columns. Put {{column}} into it")
    try:
        computed = with_sql(frame, wanted)
        computed.collect_schema()
    except PolarsError:
        # Such as an aggregate over all rows, which a statement takes only together with OVER.
        return frame.with_columns(pl.sql_expr(sql).alias(into) for into, sql in wanted.items())
    return computed
