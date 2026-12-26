from typing import Any

import polars as pl
from pydantic import Field

from datenstrecke.engine.checks.base import Check, Subject, Verdict, counted
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.ops.base import Columns


class NotNull(Check):
    not_null: Columns = Field(description="No listed column contains a null")

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {column: pl.col(column).null_count() for column in self.not_null}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        nulls = {column: count for column, count in values.items() if count}
        detail = ", ".join(f"{column} has {counted(count, 'null', 'nulls')}" for column, count in nulls.items())
        return Verdict(not nulls, detail, float(sum(nulls.values())))

    def violations(self, frame: pl.LazyFrame, context: Context) -> pl.LazyFrame:
        return frame.filter(pl.any_horizontal(pl.col(self.not_null).is_null()))
