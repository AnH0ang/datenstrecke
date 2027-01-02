"""Steps that fit the content of a column, each with what was found in it."""

from collections.abc import Iterator
from typing import Any

import polars as pl
from polars.exceptions import PolarsError
from pydantic import BaseModel

from datenstrecke.checks.bounds import counted
from datenstrecke.connections.types.amounts import amount_pattern
from datenstrecke.core.expressions import literal, quoted
from datenstrecke.snapshots.statistics import ColumnStats

MOST = 4
"""More than this many hide the ones that matter."""
PATTERNS = {
    "whole": r"^[+-]?\d{1,18}$",
    "number": r"^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$",
    "amount": amount_pattern(".", ","),
    "comma": r",\d+\s*$",
    "code": r"^0\d",
    "day": r"^\d{4}-\d{2}-\d{2}$",
    "moment": r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?$",
    "german_day": r"^\d{1,2}\.\d{1,2}\.\d{4}$",
    "email": r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    "url": r"^https?://\S+$",
    "spaced": r"^\s|\s$",
    "empty": r"^$",
}
YES = {"true": "false", "yes": "no", "y": "n", "ja": "nein"}


class Suggestion(BaseModel):
    title: str
    reason: str
    op: dict[str, Any]


def identifier(name: str) -> str:
    """A column name as SQL reads it, with quotes only where it needs them."""
    try:
        plain = pl.sql_expr(name).meta.root_names() == [name]
    except PolarsError:
        plain = False
    return name if plain else quoted(name)


def replaced(name: str, expression: str) -> dict[str, Any]:
    return {"with_columns": {name: expression}}


def suggestions(values: pl.Series, stats: ColumnStats) -> list[Suggestion]:
    """The most useful ones first. `values` is the sample that the statistics describe."""
    known = values.drop_nulls()
    found: list[Suggestion] = []
    if len(known):
        dtype = values.dtype
        if dtype == pl.String:
            found += text_suggestions(known, stats)
        elif dtype.is_numeric():
            found += number_suggestions(known, stats)
        elif dtype.is_temporal():
            found += time_suggestions(known, stats)
        elif isinstance(dtype, pl.List):
            longest = known.list.len().max()
            reason = f"A list holds up to {longest} items"
            found.append(Suggestion(title="One row per item", reason=reason, op={"explode": [stats.name]}))
            count = {"from_list": {"column": stats.name, "take": "length", "into": f"{stats.name}_count"}}
            found.append(Suggestion(title="Count the items", reason=reason, op=count))
    return [*found, *column_suggestions(values, stats)][:MOST]


def text_suggestions(known: pl.Series, stats: ColumnStats) -> Iterator[Suggestion]:
    name, column, rows = stats.name, identifier(stats.name), len(known)
    counts = {key: int(known.str.contains(pattern).sum()) for key, pattern in PATTERNS.items()}
    filled = rows - counts["empty"]
    whole, number = counts["whole"], counts["number"]
    if filled and not counts["code"] and number >= 0.9 * filled:
        # A cast of all values is loud about a later one that does not fit. The other one is only for known misfits.
        integers = whole == number
        if number == rows:
            op = {"cast": {name: "Int64" if integers else "Float64"}}
            yield Suggestion(title="Change to a number", reason="Every value is a number", op=op)
        else:
            op = replaced(name, f"TRY_CAST({column} AS {'BIGINT' if integers else 'DOUBLE'})")
            reason = f"No number in {rows - number:,} of {rows:,} values, which become null"
            yield Suggestion(title="Change to a number", reason=reason, op=op)
    elif counts["comma"] and counts["amount"] == rows and not counts["spaced"]:
        op = replaced(name, f"CAST(REPLACE(REPLACE({column}, '.', ''), ',', '.') AS DOUBLE)")
        yield Suggestion(title="Change to a number", reason="Every value is a number such as 1.234,56", op=op)
    elif filled and counts["day"] == rows:
        op = replaced(name, f"CAST({column} AS DATE)")
        yield Suggestion(title="Change to a date", reason="Every value is a date", op=op)
    elif filled and counts["moment"] == rows:
        op = replaced(name, f"CAST({column} AS TIMESTAMP)")
        yield Suggestion(title="Change to a time", reason="Every value is a date with a time", op=op)
    elif filled and counts["german_day"] == rows:
        op = replaced(name, f"TO_DATE({column}, '%d.%m.%Y')")
        yield Suggestion(title="Change to a date", reason="Every value is a date such as 31.12.2026", op=op)
    if counts["spaced"]:
        reason = f"Outer spaces in {counted(counts['spaced'], 'value', 'values')}"
        yield Suggestion(title="Remove outer spaces", reason=reason, op=replaced(name, f"TRIM({column})"))
    if counts["empty"]:
        reason = f"Empty text in {counted(counts['empty'], 'row', 'rows')}"
        yield Suggestion(title="Turn empty texts into null", reason=reason, op=replaced(name, f"NULLIF({column}, '')"))
    words = known.str.to_lowercase()
    distinct = words.n_unique()
    if distinct < known.n_unique():
        variants = counted(known.n_unique() - distinct, "value", "values")
        reason = f"{variants} written like another one, except for upper and lower case"
        yield Suggestion(title="Write in lower case", reason=reason, op=replaced(name, f"LOWER({column})"))
    pair = set(words.unique()) if distinct == 2 else set()
    for yes, no in YES.items():
        if pair == {yes, no}:
            reason = f"The only values are {yes} and {no}"
            op = replaced(name, f"LOWER({column}) = {literal(yes)}")
            yield Suggestion(title="Turn into true and false", reason=reason, op=op)
    for sign in ";|":
        several = int(known.str.contains(sign, literal=True).sum())
        if several >= 0.5 * rows:
            reason = f"A {sign} in {several:,} of {rows:,} values"
            op = replaced(name, f"STRING_TO_ARRAY({column}, {literal(sign)})")
            yield Suggestion(title=f"Split at {sign} into a list", reason=reason, op=op)
    if counts["email"] >= 0.9 * rows:
        op = {"email_parts": {"column": name}}
        yield Suggestion(title="Split into name and domain", reason="The values are e-mail addresses", op=op)
    if counts["url"] >= 0.9 * rows:
        op = {"url_parts": {"column": name, "parts": ["host", "path"]}}
        yield Suggestion(title="Take the host and the path", reason="The values are web addresses", op=op)
    if 1 < distinct <= 20 and rows >= 5 * distinct:
        op = {"group_by": {"by": [name], "agg": {"rows": "COUNT(*)"}}}
        yield Suggestion(title="Count the rows per value", reason=f"There are only {distinct} values", op=op)


def number_suggestions(known: pl.Series, stats: ColumnStats) -> Iterator[Suggestion]:
    name, column = stats.name, identifier(stats.name)
    if set(known.unique().head(3)) == {0, 1}:
        op = replaced(name, f"{column} = 1")
        yield Suggestion(title="Turn into true and false", reason="The only values are 0 and 1", op=op)
        return
    if known.dtype.is_float() and known.is_finite().all() and (known == known.round()).all():
        reason = "No value has a fraction"
        yield Suggestion(title="Change to whole numbers", reason=reason, op={"cast": {name: "Int64"}})
    low, high = stats.q25, stats.q75
    if low is None or high is None or low == high:
        return
    # Three times the middle half is the usual bound for extreme values.
    least, most = low - 3 * (high - low), high + 3 * (high - low)
    outside = int(((known < least) | (known > most)).sum())
    if outside:
        reason = f"{counted(outside, 'value', 'values')} far from the others"
        kept = f"{column} BETWEEN {least:.6g} AND {most:.6g}"
        op = {"filter": f"{kept} OR {column} IS NULL" if stats.nulls else kept}
        yield Suggestion(title="Leave out extreme values", reason=reason, op=op)


def time_suggestions(known: pl.Series, stats: ColumnStats) -> Iterator[Suggestion]:
    name, column = stats.name, identifier(stats.name)
    if isinstance(known.dtype, pl.Datetime) and (known == known.dt.truncate("1d")).all():
        reason = "Every time is midnight"
        yield Suggestion(title="Change to a date", reason=reason, op={"cast": {name: "Date"}})
    if known.dtype in (pl.Date, pl.Datetime):
        months = known.dt.truncate("1mo").n_unique()
        if months > 1:
            op = replaced(f"{name}_month", f"DATE_TRUNC('month', {column})")
            yield Suggestion(title="Take the month", reason=f"The values span {months:,} months", op=op)


def column_suggestions(values: pl.Series, stats: ColumnStats) -> Iterator[Suggestion]:
    """What fits any type: nulls, one value for all rows, and keys that repeat."""
    name, rows = stats.name, len(values)
    if not rows:
        return
    drop = {"drop": [name]}
    if stats.nulls == rows:
        yield Suggestion(title="Drop the column", reason="Every value is null", op=drop)
        return
    if stats.distinct == 1 and not stats.nulls and rows > 1:
        yield Suggestion(title="Drop the column", reason="Every row has the same value", op=drop)
        return
    share = f"Null in {stats.nulls:,} of {rows:,} rows"
    if stats.nulls >= 0.6 * rows:
        yield Suggestion(title="Drop the column", reason=share, op=drop)
    elif stats.nulls:
        yield Suggestion(title="Drop the rows with nulls", reason=share, op={"drop_nulls": [name]})
        dtype = values.dtype
        fill = 0 if dtype.is_numeric() else "unknown" if dtype == pl.String else False if dtype == pl.Boolean else None
        if fill is not None:
            op = {"fill_null": {"columns": [name], "value": fill}}
            yield Suggestion(title=f"Fill the nulls with {str(fill).lower()}", reason=share, op=op)
        if dtype.is_numeric():
            op = {"fill_null": {"columns": [name], "strategy": "median"}}
            yield Suggestion(title="Fill the nulls with the median", reason=share, op=op)
    repeated = rows - stats.nulls - (values.drop_nulls().n_unique() if stats.distinct else 0)
    if stats.distinct and 0 < repeated <= 0.1 * rows:
        op = {"unique": {"by": [name], "keep": "first"}}
        reason = f"Unique except for {counted(repeated, 'row', 'rows')}"
        yield Suggestion(title="Keep one row per value", reason=reason, op=op)
