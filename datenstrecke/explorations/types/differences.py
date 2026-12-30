from collections.abc import Iterator
from typing import Literal

import polars as pl
from pydantic import BaseModel

from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.messages import column_missing
from datenstrecke.explorations.types.base import Found
from datenstrecke.explorations.types.base_comparison import BaseComparison
from datenstrecke.explorations.types.pair import Pair
from datenstrecke.runs.workspace import Workspace


class DifferencesAnswer(BaseModel):
    keys: list[str]
    offset: int


class Differences(BaseComparison):
    """One page of the rows that are different between two snapshots, by their key."""

    type: Literal["differences"] = "differences"
    kind: Literal["added", "removed", "changed"] = "changed"
    column: str = ""
    """Of changed rows: only the ones in which this column has another value."""
    offset: int = 0
    limit: int = 100

    def explore(self, workspace: Workspace) -> Found:
        pair = self.pair(workspace)
        if pair is None:
            raise DefinitionError("Name the columns that name a row, to see which rows are different")
        if self.column and self.column not in pair.shared:
            raise DefinitionError(column_missing(self.column, pair.shared))
        # Each part is read only as long as the page has room, because the number of all rows is known already.
        pages: list[pl.DataFrame] = []
        skip, room = self.offset, self.limit
        for part in self.parts(pair):
            ordered = part.sort(pair.keys, nulls_last=True)
            page, counted = pl.collect_all([ordered.slice(skip, room), part.select(pl.len())], engine="streaming")
            pages.append(page)
            skip, room = max(skip - counted.item(), 0), room - page.height
            if not room:
                break
        return Found(DifferencesAnswer(keys=pair.keys, offset=self.offset), pl.concat(pages))

    def parts(self, pair: Pair) -> Iterator[pl.LazyFrame]:
        match self.kind:
            case "added":
                return pair.alone(pair.after, pair.before)
            case "removed":
                return pair.alone(pair.before, pair.after)
            case "changed":
                return pair.changed(self.column)
