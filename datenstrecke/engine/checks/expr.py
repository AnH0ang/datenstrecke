from typing import Any

import polars as pl
from pydantic import Field

from datenstrecke.engine.checks.base import Check, Subject, Verdict, counted
from datenstrecke.engine.expressions import Context


class Expression(Check):
    expr: str = Field(description="The expression is true for every row")

    def computed(self, context: Context) -> str:
        return context.render(self.expr)

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {"broken": (~pl.col(computed).fill_null(False)).sum()}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        broken = int(values["broken"] or 0)
        detail = f"{counted(broken, 'row breaks', 'rows break')} the rule" if broken else ""
        return Verdict(broken == 0, detail, float(broken))

    def violations(self, frame: pl.LazyFrame, context: Context) -> pl.LazyFrame:
        return frame.sql(f"SELECT * FROM self WHERE NOT COALESCE(({self.computed(context)}), FALSE)")
