from typing import Literal

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.explorations.base import BaseExploration, Found
from datenstrecke.engine.workspace import Workspace


class Page(BaseModel):
    offset: int
    total: int
    """All rows that fit the filters."""


class Rows(BaseExploration):
    """One page of rows."""

    type: Literal["rows"] = "rows"
    sort: str = ""
    descending: bool = False
    offset: int = 0
    rows: int = 1_000

    def explore(self, workspace: Workspace) -> Found:
        frame = self.frame(workspace)
        total = frame.select(pl.len())
        if self.sort:
            # Equal values keep their order, so that no row shows up on two pages.
            frame = frame.sort(self.sort, descending=self.descending, nulls_last=True, maintain_order=True)
        page, counted = pl.collect_all([frame.slice(self.offset, self.rows), total], engine="streaming")
        return Found(Page(offset=self.offset, total=counted.item()), page)
