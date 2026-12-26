from typing import Any

import polars as pl
from pydantic import Field

from datenstrecke.engine.checks.base import Check, Subject, Verdict, counted
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.ops.base import Columns


class UniqueKey(Check):
    unique: Columns = Field(description="The listed columns identify each row")

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {"repeated": pl.len() - pl.struct(self.unique).n_unique()}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        repeated = max(int(values["repeated"] or 0), 0)
        detail = f"{counted(repeated, 'row repeats', 'rows repeat')} an earlier key" if repeated else ""
        return Verdict(repeated == 0, detail, float(repeated))

    def violations(self, frame: pl.LazyFrame, context: Context) -> pl.LazyFrame:
        return frame.filter(pl.struct(self.unique).is_duplicated()).sort(self.unique)
