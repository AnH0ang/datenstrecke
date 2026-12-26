from typing import Annotated, Any

import polars as pl
from pydantic import Field

from datenstrecke.engine.checks.base import Check, Subject, Verdict, counted
from datenstrecke.engine.expressions import Context


class AcceptedValues(Check):
    accepted_values: Annotated[
        dict[str, list[str | int | float | bool]],
        Field(min_length=1, description="A column holds only listed values"),
    ]

    def outside(self, column: str) -> pl.Expr:
        return pl.col(column).is_not_null() & ~pl.col(column).is_in(self.accepted_values[column])

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {column: self.outside(column).sum() for column in self.accepted_values}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        found = {column: int(count or 0) for column, count in values.items() if count}
        detail = ", ".join(f"{column} has {counted(n, 'other value', 'other values')}" for column, n in found.items())
        return Verdict(not found, detail, float(sum(found.values())))

    def violations(self, frame: pl.LazyFrame, context: Context) -> pl.LazyFrame:
        return frame.filter(pl.any_horizontal(self.outside(column) for column in self.accepted_values))
