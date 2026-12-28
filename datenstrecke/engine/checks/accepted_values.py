from typing import Annotated, Any

import polars as pl
from pydantic import Field

from datenstrecke.engine.checks.base import Subject
from datenstrecke.engine.checks.base_rows import BaseRowCheck
from datenstrecke.engine.checks.bounds import Verdict, counted


class AcceptedValues(BaseRowCheck):
    accepted_values: Annotated[
        dict[str, list[str | int | float | bool]],
        Field(min_length=1, description="A column holds only listed values"),
    ]

    def outside(self) -> dict[str, pl.Expr]:
        return {
            column: pl.col(column).is_not_null() & ~pl.col(column).is_in(values)
            for column, values in self.accepted_values.items()
        }

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        outside = self.outside()
        others = pl.struct(expr.sum().alias(column) for column, expr in outside.items())
        return {"others": others, "broken": pl.any_horizontal(outside.values()).sum(), "rows": pl.len()}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        others = values["others"]
        found = [
            f"{name} has {counted(count, 'other value', 'other values')}" for name, count in others.items() if count
        ]
        return self.judged(", ".join(found), values["broken"], values["rows"], sum(others.values()))

    def violations(self, subject: Subject) -> pl.LazyFrame:
        return subject.frame.filter(pl.any_horizontal(self.outside().values()))
