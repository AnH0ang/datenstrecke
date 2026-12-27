from typing import Any, override

import polars as pl
from pydantic import Field

from datenstrecke.engine.checks.base import BaseCheck, Subject, Verdict, counted
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.ops.fields import Columns


class UniqueKey(BaseCheck):
    unique: Columns = Field(description="The listed columns identify each row")

    @override
    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {"repeated": pl.len() - pl.struct(self.unique).n_unique()}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        repeated = values["repeated"]
        detail = f"{counted(repeated, 'row repeats', 'rows repeat')} an earlier key" if repeated else ""
        return Verdict.of(not repeated, detail, repeated)

    @override
    def violations(self, frame: pl.LazyFrame, context: Context) -> pl.LazyFrame:
        return frame.filter(pl.struct(self.unique).is_duplicated()).sort(self.unique)
