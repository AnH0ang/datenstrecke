from typing import Literal

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.explorations.base import Found
from datenstrecke.engine.explorations.base_comparison import BaseComparison
from datenstrecke.engine.explorations.pair import NEW, OLD, Pair
from datenstrecke.engine.statistics import ColumnStats
from datenstrecke.engine.workspace import Workspace


class ColumnChange(BaseModel):
    """One column in both snapshots. None where a snapshot does not have it."""

    name: str
    before: ColumnStats | None
    after: ColumnStats | None
    differ: int | None = None
    """Rows of both snapshots in which it has another value. None for a key, and for what cannot be compared."""


class RowChanges(BaseModel):
    keys: list[str]
    both: int
    """Rows whose key is in both snapshots."""
    added: int
    removed: int
    changed: int
    """Rows of both in which any column has another value."""


class ComparisonAnswer(BaseModel):
    before: int
    """Rows of the older snapshot."""
    after: int
    rows: RowChanges | None
    """None as long as nothing names a row."""
    columns: list[ColumnChange]


class Comparison(BaseComparison):
    """What is different between two snapshots: the schema, the statistics and, with a key, the rows."""

    type: Literal["comparison"] = "comparison"

    def explore(self, workspace: Workspace) -> Found:
        old, new = (manifest.output for manifest in self.manifests(workspace))
        assert old
        assert new
        pair = self.pair(workspace)
        rows, differ = changes_count(pair) if pair else (None, {})
        before, after = ({column.name: column for column in output.columns} for output in (old, new))
        columns = [
            ColumnChange(name=name, before=before.get(name), after=after.get(name), differ=differ.get(name))
            for name in dict.fromkeys([*after, *before])
        ]
        return Found(ComparisonAnswer(before=old.rows, after=new.rows, rows=rows, columns=columns))


def changes_count(pair: Pair) -> tuple[RowChanges, dict[str, int]]:
    """How many rows are different, and in how many of them each column is."""
    old, new = pl.col(OLD), pl.col(NEW)
    found = {
        "both": old & new,
        "added": ~old,
        "removed": ~new,
        "changed": old & new & pair.any_differs,
    }
    # Numbered, because a column can have any name.
    single = {str(at): old & new & differs for at, differs in enumerate(pair.differs.values())}
    wanted = [expr.sum().alias(name) for name, expr in (found | single).items()]
    parts = pl.concat([joined.select(wanted).collect(engine="streaming") for joined in pair.both()])
    total = parts.sum().row(0, named=True)
    counts = RowChanges(keys=pair.keys, **{name: total[name] for name in found})
    return counts, {name: total[str(at)] for at, name in enumerate(pair.shared)}
