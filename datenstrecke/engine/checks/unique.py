from typing import Any

import polars as pl
from pydantic import Field

from datenstrecke.engine.checks.base import Subject
from datenstrecke.engine.checks.base_rows import BaseRowCheck
from datenstrecke.engine.checks.bounds import Verdict, counted
from datenstrecke.engine.ops.fields import Columns


class UniqueKey(BaseRowCheck):
    unique: Columns = Field(description="The listed columns identify each row")

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {"repeated": pl.len() - pl.struct(self.unique).n_unique(), "rows": pl.len()}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        repeated = values["repeated"]
        detail = f"{counted(repeated, 'row repeats', 'rows repeat')} an earlier key" if repeated else ""
        return self.judged(detail, repeated, values["rows"])

    def violations(self, subject: Subject) -> pl.LazyFrame:
        return subject.frame.filter(pl.struct(self.unique).is_duplicated()).sort(self.unique)
