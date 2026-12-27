from typing import Any, override

import polars as pl
from pydantic import Field

from datenstrecke.engine.checks.base import BaseCheck, Subject, Verdict, counted
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.ops.fields import Columns


class NotNull(BaseCheck):
    not_null: Columns = Field(description="No listed column contains a null")

    @override
    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {column: pl.col(column).null_count() for column in self.not_null}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        found = [f"{column} has {counted(count, 'null', 'nulls')}" for column, count in values.items() if count]
        return Verdict.of(not found, ", ".join(found), sum(values.values()))

    @override
    def violations(self, frame: pl.LazyFrame, context: Context) -> pl.LazyFrame:
        return frame.filter(pl.any_horizontal(pl.col(self.not_null).is_null()))
