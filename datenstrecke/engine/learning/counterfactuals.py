"""The smallest changes of a row after which a model says something else."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import polars as pl

from datenstrecke.engine.learning.effects import values_tried

STARTS = 20
"""How many ways to the wanted result are made smaller. Every one takes a few hundred predictions."""

type Row = dict[str, Any]


@dataclass(frozen=True)
class Search:
    """Starts from rows that have the wanted result, and takes back every change that is not needed for it."""

    row: Row
    sample: pl.DataFrame
    """Rows that exist, with the same columns. Every value of a result comes from one of them."""
    wanted: Callable[[pl.DataFrame], Any]
    """Which rows have the wanted result."""
    fixed: frozenset[str] = frozenset()
    """What cannot be changed, such as an age."""

    def run(self, count: int) -> list[Row]:
        """The best rows, each with other columns changed."""
        free = [name for name in self.sample.columns if name not in self.fixed]
        kept = {name: self.row[name] for name in self.fixed}
        # One change alone is the best answer, so all of these are tried, and then whole rows of other people.
        starts = [{**self.row, name: value} for name in free for value in values_tried(self.sample[name])]
        starts += [{**row, **kept} for row in self.sample.iter_rows(named=True)]
        smallest: dict[frozenset[str], Row] = {}
        for start in sorted(self.good(starts), key=self.cost)[:STARTS]:
            found = self.near(self.shrink(start))
            changed = frozenset(self.changed(found))
            if changed and (changed not in smallest or self.cost(found) < self.cost(smallest[changed])):
                smallest[changed] = found
        return sorted(smallest.values(), key=self.cost)[:count]

    def good(self, rows: list[Row]) -> list[Row]:
        if not rows:
            return []
        fits = self.wanted(pl.DataFrame(rows, schema=self.sample.schema))
        return [row for row, fit in zip(rows, fits, strict=True) if fit]

    def changed(self, row: Row) -> list[str]:
        return [name for name, value in row.items() if value != self.row[name]]

    def far(self, name: str, value: Any) -> float:
        """How large a change is, from 0 to 1. A number or a date is measured by the ones that exist."""
        if value == self.row[name]:
            return 0
        before, after = measured(self.row[name]), measured(value)
        if before is None or after is None:
            return 1
        low, high = (measured(end) or 0 for end in (self.sample[name].min(), self.sample[name].max()))
        width = high - low
        return min(abs(after - before) / width, 1) if width else 1

    def cost(self, row: Row) -> float:
        """Fewer changes come before smaller ones."""
        return sum(1 + self.far(name, row[name]) for name in self.changed(row))

    def shrink(self, row: Row) -> Row:
        """Take back one change after the other, the largest first, as long as the result stays."""
        while options := self.good([{**row, name: self.row[name]} for name in self.changed(row)]):
            row = min(options, key=self.cost)
        return row

    def near(self, row: Row) -> Row:
        """Move every changed number and date as close to its old value as the result allows."""
        for name in self.changed(row):
            before, after = self.row[name], row[name]
            if measured(before) is not None and measured(after) is not None:
                low, high = sorted((before, after))
                between = self.sample[name].filter(self.sample[name].is_between(low, high)).unique().to_list()
                row = min([row, *self.good([{**row, name: value} for value in between])], key=self.cost)
        return row


def measured(value: Any) -> float | None:
    """What a value is compared by: itself, or the seconds of a date. None for a category."""
    if isinstance(value, datetime):
        return (value - datetime(1970, 1, 1)).total_seconds()
    return value if isinstance(value, float) else None
