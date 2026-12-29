"""What the builds of a dataset measured, which the store keeps for longer than their snapshots."""

import math
from typing import Self

from pydantic import BaseModel

from datenstrecke.snapshots.statistics import ColumnStats

KEPT = 100
"""How many builds of a dataset each environment remembers."""


class Build(BaseModel):
    """The numbers of one snapshot that a check can compare with."""

    rows: int
    columns: dict[str, dict[str, float]]
    """Column to its statistics by name. What is no number has only the number of its distinct values."""

    @classmethod
    def of(cls, rows: int, columns: list[ColumnStats]) -> Self:
        return cls(rows=rows, columns={column.name: numbers(column, rows) for column in columns})

    def value(self, name: str, column: str | None) -> float | None:
        """A statistic of a column, or the number of rows."""
        return self.rows if column is None else self.columns.get(column, {}).get(name)


def numbers(column: ColumnStats, rows: int) -> dict[str, float]:
    found: dict[str, float | str | None] = {}
    if column.distinct is not None:
        # The statistics count null as a value of its own.
        found["distinct"] = column.distinct - bool(column.nulls)
    if column.mean is not None:
        found |= {name: getattr(column, name) for name in ("min", "max", "mean", "median", "std")}
        found["sum"] = column.mean * (rows - column.nulls - column.nans)
    known = {name: float(value) for name, value in found.items() if value is not None}
    return {name: value for name, value in known.items() if math.isfinite(value)}
