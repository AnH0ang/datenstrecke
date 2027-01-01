"""Checks that a snapshot passes already, each with what was found in its rows."""

from collections.abc import Iterator
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel

from datenstrecke.checks.bounds import counted, figure
from datenstrecke.snapshots.manifest import Manifest
from datenstrecke.snapshots.statistics import EXACT, ColumnStats

MOST = 10
"""More than this many hide the ones that matter."""
RECENT = 7
"""A newest value that is older than this many days belongs to a table that is not kept up to date."""


class Proposal(BaseModel):
    title: str
    reason: str
    check: dict[str, Any]


def proposals(manifest: Manifest) -> list[Proposal]:
    """The most useful ones first. They come from the statistics of all rows, so no row is read again."""
    if manifest.output is None or not manifest.output.rows:
        return []
    rows, columns = manifest.output.rows, manifest.output.columns
    found = [
        *key_proposals(columns, rows),
        *null_proposals(columns, rows),
        *value_proposals(columns, rows),
        *age_proposals(columns, manifest.run_date),
        Proposal(
            title="About as many rows as usual",
            reason=f"Learned from the last builds. This one has {counted(rows, 'row', 'rows')}",
            check={"usual": {"name": "rows"}, "severity": "warn"},
        ),
        *sign_proposals(columns, rows),
    ]
    return found[:MOST]


def key_proposals(columns: list[ColumnStats], rows: int) -> Iterator[Proposal]:
    """The one column that looks most like a key."""
    # Above this many rows, the number of distinct values is an estimate.
    whole = [column for column in columns if rows <= EXACT and column.distinct == rows and not column.nulls]
    keys = [column.name for column in whole if column.type == "String" or "Int" in column.type]
    for name in sorted(keys, key=lambda name: not identifies(name))[:1]:
        reason = f"A value of its own in each of {counted(rows, 'row', 'rows')}"
        yield Proposal(title=f"{name} is unique", reason=reason, check={"unique": [name]})


def null_proposals(columns: list[ColumnStats], rows: int) -> Iterator[Proposal]:
    full = [column.name for column in columns if not column.nulls]
    if full:
        more = f" and {len(full) - 3} more" if len(full) > 3 else ""
        title = f"No nulls in {', '.join(full[:3])}{more}"
        reason = f"No null in {counted(rows, 'row', 'rows')}"
        yield Proposal(title=title, reason=reason, check={"not_null": full})


def value_proposals(columns: list[ColumnStats], rows: int) -> Iterator[Proposal]:
    """Texts of which only a few exist. The statistics list the ten most frequent ones."""
    for column in columns:
        values = [item.label for item in column.histogram]
        distinct = (column.distinct or 0) - bool(column.nulls)
        if column.type == "String" and 1 < distinct == len(values) and rows >= 5 * distinct:
            reason = f"{distinct} distinct values in {rows:,} rows"
            title = f"{column.name} is one of {', '.join(values)}"
            yield Proposal(title=title, reason=reason, check={"accepted_values": {column.name: values}})


def age_proposals(columns: list[ColumnStats], run_date: str) -> Iterator[Proposal]:
    for column in columns:
        if run_date and column.type.startswith("Date") and column.max is not None:
            newest = datetime.fromisoformat(str(column.max)).date()
            age = (date.fromisoformat(run_date) - newest).days
            if 0 <= age <= RECENT:
                title = f"{column.name} is at most {counted(age + 1, 'day', 'days')} old"
                reason = f"The newest value was from {newest}, in the build of {run_date}"
                check = {"freshness": {"column": column.name, "max_age": f"{age + 1}d"}}
                yield Proposal(title=title, reason=reason, check=check)


def sign_proposals(columns: list[ColumnStats], rows: int) -> Iterator[Proposal]:
    """Numbers that are never negative. What identifies a row is no quantity."""
    for column in columns:
        # Only numbers have a mean.
        if column.mean is None or column.min is None or column.max is None:
            continue
        least, most = float(column.min), float(column.max)
        # Between 100 and 124 are the numbers of stations. A quantity comes closer to zero than that.
        if 0 <= least <= most - least and column.distinct != rows and not identifies(column.name):
            reason = f"The smallest value in {counted(rows, 'row', 'rows')} is {figure(least)}"
            check = {"statistic": {"column": column.name, "name": "min", "min": 0}}
            yield Proposal(title=f"{column.name} is never negative", reason=reason, check=check)


def identifies(name: str) -> bool:
    return name.lower() == "id" or name.lower().endswith(("_id", "_key", "_code", "_no", "_nr", "_number"))
