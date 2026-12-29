from itertools import combinations
from typing import Literal

import polars as pl
from pydantic import BaseModel

from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.messages import column_missing
from datenstrecke.explorations.types.base import BaseExploration, Found
from datenstrecke.runs.workspace import Workspace

ROWS = 100_000
"""Rows that the relations are measured on. Of more, every second or tenth is taken."""
COLUMNS = 30
"""Columns that are compared with each other. One target is compared with every column."""
VALUES = 50
"""Values that a column of text can have. With more of them, such as names, it seems related to everything."""

type Measure = Literal["pearson", "correlation_ratio", "cramers_v"]


class Relation(BaseModel):
    """How strongly two columns go together: 0 is not at all, and 1 or -1 completely."""

    a: str
    b: str
    measure: Measure
    value: float | None
    """None if it cannot be told, for example because one of the two never changes."""


class RelationsAnswer(BaseModel):
    columns: list[str]
    skipped: list[str]
    """Columns that cannot be compared: nested ones, and text with too many values."""
    relations: list[Relation]
    rows: int
    total: int


class Relations(BaseExploration):
    """How the columns of a dataset go together, pair by pair or for one target.

    Numbers are compared by the correlation of Pearson, categories by the V of Cramér, and a category with a number
    by the correlation ratio: the share of the spread that the groups explain, as a root.
    """

    type: Literal["relations"] = "relations"
    target: str = ""

    def explore(self, workspace: Workspace) -> Found:
        frame = self.frame(workspace)
        schema = frame.collect_schema()
        if self.target and self.target not in schema:
            raise DefinitionError(column_missing(self.target, schema))
        total = frame.select(pl.len()).collect().item()
        numbers = [name for name, dtype in schema.items() if countable(dtype)]
        texts = [name for name, dtype in schema.items() if dtype in (pl.String, pl.Categorical, pl.Enum)]
        thinned = frame.gather_every(max(total // ROWS, 1)).select(
            *(pl.col(name).to_physical().cast(pl.Float64).fill_nan(None) for name in numbers),
            *(pl.col(name).cast(pl.String) for name in texts),
        )
        data = thinned.collect()
        groups = [name for name in texts if data[name].n_unique() <= VALUES]
        usable = [name for name in schema if name in numbers or name in groups]
        if self.target and self.target not in usable:
            raise DefinitionError(f"{self.target} has too many different values to compare other columns with")
        if self.target:
            pairs = [(self.target, name) for name in usable if name != self.target]
        else:
            usable = usable[:COLUMNS]
            pairs = list(combinations(usable, 2))
        return Found(
            RelationsAnswer(
                columns=usable,
                skipped=[name for name in schema if name not in numbers and name not in groups],
                relations=relations(data, pairs, set(groups)),
                rows=data.height,
                total=total,
            )
        )


def countable(dtype: pl.DataType) -> bool:
    """Whether a column can be read as a number: true is 1, and a time is its distance from 1970."""
    return dtype.is_numeric() or dtype.is_temporal() or dtype == pl.Boolean


def relations(data: pl.DataFrame, pairs: list[tuple[str, str]], groups: set[str]) -> list[Relation]:
    found = []
    for a, b in pairs:
        measure: Measure
        both = data.select(a, b).drop_nulls()
        if a in groups and b in groups:
            measure, value = "cramers_v", cramers_v(both, a, b)
        elif a in groups or b in groups:
            measure = "correlation_ratio"
            value = correlation_ratio(both, *((a, b) if a in groups else (b, a)))
        else:
            measure, value = "pearson", both.select(pl.corr(a, b)).item()
        known = value is not None and abs(value) <= 1.000001
        found.append(Relation(a=a, b=b, measure=measure, value=round(value, 4) if known else None))
    return found


def correlation_ratio(data: pl.DataFrame, group: str, number: str) -> float | None:
    """The root of the share of the variance that lies between the groups."""
    mean = data[number].mean()
    spread = data.select(((pl.col(number) - mean) ** 2).sum()).item()
    if not spread:
        return None
    parts = data.group_by(group).agg(pl.len().alias("n"), pl.col(number).mean().alias("mean"))
    return (parts.select((pl.col("n") * (pl.col("mean") - mean) ** 2).sum()).item() / spread) ** 0.5


def cramers_v(data: pl.DataFrame, a: str, b: str) -> float | None:
    """The chi-squared statistic of the two columns, on a scale from 0 to 1.

    With the correction of Bergsma. Without it, two unrelated columns with many values seem to be related.
    """
    rows = data.height
    cells = data.group_by(a, b).len("n")
    of_a, of_b = (
        cells.group_by(a).agg(pl.col("n").sum().alias("of_a")),
        cells.group_by(b).agg(pl.col("n").sum().alias("of_b")),
    )
    if of_a.height < 2 or of_b.height < 2:
        return None
    expected = pl.col("of_a") * pl.col("of_b") / rows
    # Pairs of values that never occur have no row here, and would add nothing to the sum.
    phi = cells.join(of_a, on=a).join(of_b, on=b).select((pl.col("n") ** 2 / expected).sum()).item() / rows - 1
    width, height = of_a.height, of_b.height
    phi = max(phi - (width - 1) * (height - 1) / (rows - 1), 0)
    smallest = min(width - (width - 1) ** 2 / (rows - 1), height - (height - 1) ** 2 / (rows - 1)) - 1
    return min((phi / smallest) ** 0.5, 1) if smallest > 0 else None
