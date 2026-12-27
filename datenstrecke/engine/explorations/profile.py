import tempfile
from pathlib import Path
from typing import Literal

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.explorations.base import BaseExploration, Found
from datenstrecke.engine.statistics import ColumnStats, statistics
from datenstrecke.engine.workspace import Workspace


class ProfileAnswer(BaseModel):
    rows: int
    columns: list[ColumnStats]


class Profile(BaseExploration):
    """The statistics that a build records, for a dataset without a snapshot and for a snapshot from before them."""

    type: Literal["profile"] = "profile"

    def explore(self, workspace: Workspace) -> Found:
        # Every statistic scans the rows again, so they are read from their source once.
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "rows.parquet"
            self.frame(workspace).sink_parquet(path)
            kept = pl.scan_parquet(path)
            rows = kept.select(pl.len()).collect().item()
            return Found(ProfileAnswer(rows=rows, columns=statistics(kept, rows)))
