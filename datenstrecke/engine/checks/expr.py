from typing import Any

import polars as pl
from pydantic import Field

from datenstrecke.engine.checks.base import BaseCheck, Subject, Verdict, counted
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.sql import self_run


class Expression(BaseCheck):
    expr: str = Field(description="The expression is true for every row")

    def rule(self, context: Context) -> str:
        return context.render(self.expr)

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {"broken": (~pl.col(computed).fill_null(False)).sum()}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        broken = values["broken"]
        detail = f"{counted(broken, 'row breaks', 'rows break')} the rule" if broken else ""
        return Verdict.of(not broken, detail, broken)

    def violations(self, frame: pl.LazyFrame, context: Context) -> pl.LazyFrame:
        return self_run(frame, f"SELECT * FROM self WHERE NOT COALESCE(({self.rule(context)}), FALSE)")
