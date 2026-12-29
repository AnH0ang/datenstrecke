"""A merge into a database table: a row whose key is there is updated, and any other row is added."""

from collections.abc import Callable
from typing import Any

import polars as pl

from datenstrecke.core.exceptions import DefinitionError, StepError
from datenstrecke.core.messages import column_missing

STAGE = "datenstrecke_rows"
"""The temporary table that holds the new rows."""


def keys_check(rows: pl.DataFrame, keys: list[str]) -> pl.DataFrame:
    """The rows, if each has a key of its own. Otherwise the result would depend on the order, or grow each time."""
    for key in keys:
        if key not in rows.columns:
            raise DefinitionError(column_missing(key, rows.columns), field="keys")
        if rows[key].null_count():
            raise StepError(f"The key column {key} has empty values, and an empty key matches nothing")
    if (count := rows.height - rows.n_unique(keys)) > 0:
        raise StepError(f"{count} {'row has' if count == 1 else 'rows have'} a key that another one has as well")
    return rows


def merge_statements(target: Any, stage: Any, keys: list[str]) -> list[Any]:
    """The update and the insert, for a database that takes them in one transaction."""
    from sqlalchemy import and_, exists, insert, select, update

    same = and_(*(target.c[key] == stage.c[key] for key in keys))
    others = {column.name: column for column in stage.c if column.name not in keys}
    new = select(stage).where(~exists().where(same))
    added = insert(target).from_select([column.name for column in stage.c], new)
    return [*([update(target).values(others).where(same)] if others else []), added]


def merge_statement(target: str, stage: str, columns: list[str], keys: list[str], quote: Callable[[str], str]) -> str:
    """The same as the one statement that the SQL standard has for it."""
    same = " AND ".join(f"t.{quote(key)} = s.{quote(key)}" for key in keys)
    others = ", ".join(f"{quote(name)} = s.{quote(name)}" for name in columns if name not in keys)
    matched = f" WHEN MATCHED THEN UPDATE SET {others}" if others else ""
    names, values = ", ".join(map(quote, columns)), ", ".join(f"s.{quote(name)}" for name in columns)
    added = f" WHEN NOT MATCHED THEN INSERT ({names}) VALUES ({values})"
    return f"MERGE INTO {target} t USING {stage} s ON ({same}){matched}{added}"
