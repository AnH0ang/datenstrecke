"""What sets each cluster apart from the other rows, column by column."""

from datetime import date, timedelta
from typing import Any, Literal

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.learning.columns import Column
from datenstrecke.engine.learning.groups import EMPTY, MOST
from datenstrecke.engine.learning.numbers import rounded, shown

LIMIT = 60
"""How many traits are kept."""


FAR = 0.2
"""A smaller distance is hardly one."""


class Trait(BaseModel):
    """The average of a number, or how often a category has a value, in each cluster and in all others together."""

    feature: str
    value: str = ""
    """Of a category. The numbers are then shares of the rows."""
    kind: Literal["number", "share", "date"] = "number"
    """A date is counted in days since 1970."""
    inside: list[float | None]
    outside: list[float | None]
    apart: list[float]
    """The distance between the two, in standard deviations of all rows."""

    def shown(self, value: float | None) -> str:
        if value is None:
            return EMPTY
        if self.kind == "date":
            return (date(1970, 1, 1) + timedelta(days=value)).isoformat()
        return f"{value:.0%}" if self.kind == "share" else shown(value)

    def told(self, place: int) -> str:
        """In words: `minutes 52.1, else 16.9`, or `plan is pro in 90%, else 12%`."""
        name = f"{self.feature} is {self.value} in" if self.kind == "share" else self.feature
        return f"{name} {self.shown(self.inside[place])}, else {self.shown(self.outside[place])}"


def traits_find(frame: pl.DataFrame, columns: list[Column], places: Any) -> list[Trait]:
    """The traits in which the clusters differ the most. `places` is the number of the cluster of each row, from 0 on.

    A text that is read word by word has none.
    """
    found: list[tuple[Trait, pl.Series]] = []
    for column in columns:
        values = frame[column.name]
        if column.kind == "text":
            continue
        if column.kind == "date":
            days = values.cast(pl.Datetime("ms")).to_physical() / 86_400_000
            found.append((trait(column.name, kind="date"), days))
        elif column.kind == "category" or values.dtype == pl.Boolean:
            found += shares_of(column.name, values)
        else:
            found.append((trait(column.name), values.cast(pl.Float64).fill_nan(None)))
    if not found:
        return []
    table = pl.DataFrame([values.alias(str(at)) for at, (_, values) in enumerate(found)])
    names, cluster = pl.all().exclude("__cluster"), pl.Series("__cluster", places)
    grouped = table.with_columns(cluster).group_by("__cluster").agg(names.sum()).sort("__cluster")
    counted = table.with_columns(cluster).group_by("__cluster").agg(names.count()).sort("__cluster")
    kept = []
    for at, (item, values) in enumerate(found):
        sums, counts, spread = grouped[str(at)].to_numpy(), counted[str(at)].to_numpy(), values.std()
        if not isinstance(spread, float) or not spread:
            # The same in every row.
            continue
        rest, others = sums.sum() - sums, counts.sum() - counts
        item.inside = [rounded(total / count) if count else None for total, count in zip(sums, counts, strict=True)]
        item.outside = [rounded(total / count) if count else None for total, count in zip(rest, others, strict=True)]
        item.apart = [
            0 if own is None or other is None else rounded((own - other) / spread)
            for own, other in zip(item.inside, item.outside, strict=True)
        ]
        kept.append(item)
    return sorted(kept, key=lambda item: -max(map(abs, item.apart)))[:LIMIT]


def traits_tell(traits: list[Trait], place: int, count: int = 3) -> list[str]:
    """What sets one cluster apart the most, in words."""
    far = sorted((item for item in traits if abs(item.apart[place]) >= FAR), key=lambda item: -abs(item.apart[place]))
    return [item.told(place) for item in far[:count]]


def trait(feature: str, value: str = "", kind: Literal["number", "share", "date"] = "number") -> Trait:
    return Trait(feature=feature, value=value, kind=kind, inside=[], outside=[], apart=[])


def shares_of(feature: str, values: pl.Series) -> list[tuple[Trait, pl.Series]]:
    """One column of ones and zeros for each frequent value."""
    named = values.cast(pl.String).fill_null(EMPTY)
    frequent = named.value_counts(sort=True)[feature].to_list()
    # Of two values, one says it all.
    shown = ["true"] if sorted(frequent) == ["false", "true"] else frequent[: 1 if len(frequent) == 2 else MOST]
    return [(trait(feature, value, "share"), (named == value).cast(pl.Float64)) for value in shown]
