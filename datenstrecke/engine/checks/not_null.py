from typing import Any

import polars as pl
from pydantic import Field

from datenstrecke.engine.checks.base import Subject
from datenstrecke.engine.checks.base_rows import BaseRowCheck
from datenstrecke.engine.checks.bounds import Verdict, counted
from datenstrecke.engine.ops.fields import Columns


class NotNull(BaseRowCheck):
    not_null: Columns = Field(description="No listed column contains a null")

    def broken(self) -> pl.Expr:
        return pl.any_horizontal(pl.col(self.not_null).is_null())

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        nulls = pl.struct(pl.col(column).null_count() for column in self.not_null)
        return {"nulls": nulls, "broken": self.broken().sum(), "rows": pl.len()}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        nulls = values["nulls"]
        found = [f"{column} has {counted(count, 'null', 'nulls')}" for column, count in nulls.items() if count]
        return self.judged(", ".join(found), values["broken"], values["rows"], sum(nulls.values()))

    def violations(self, subject: Subject) -> pl.LazyFrame:
        return subject.frame.filter(self.broken())
