from typing import Annotated, Any, override

import polars as pl
from pydantic import Field

from datenstrecke.engine.checks.base import BaseCheck, Subject, Verdict, counted
from datenstrecke.engine.expressions import Context


class AcceptedValues(BaseCheck):
    accepted_values: Annotated[
        dict[str, list[str | int | float | bool]],
        Field(min_length=1, description="A column holds only listed values"),
    ]

    def outside(self) -> dict[str, pl.Expr]:
        return {
            column: pl.col(column).is_not_null() & ~pl.col(column).is_in(values)
            for column, values in self.accepted_values.items()
        }

    @override
    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {column: outside.sum() for column, outside in self.outside().items()}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        found = [
            f"{name} has {counted(count, 'other value', 'other values')}" for name, count in values.items() if count
        ]
        return Verdict.of(not found, ", ".join(found), sum(values.values()))

    @override
    def violations(self, frame: pl.LazyFrame, context: Context) -> pl.LazyFrame:
        return frame.filter(pl.any_horizontal(self.outside().values()))
