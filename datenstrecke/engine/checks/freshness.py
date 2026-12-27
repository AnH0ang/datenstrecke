from datetime import datetime, time, timedelta
from typing import Any, override

import polars as pl
from pydantic import Field

from datenstrecke.engine.checks.base import BaseCheck, Subject, Verdict
from datenstrecke.engine.durations import Duration, duration_parse
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import BaseSpec


class Age(BaseSpec):
    column: str
    max_age: Duration = Field(description="Such as 2d, counted back from the end of the run date")


class Freshness(BaseCheck):
    freshness: Age = Field(description="The newest value of a time column is recent enough")

    @override
    def key(self, context: Context, salt: str = "") -> str:
        return super().key(context, f"{salt}|{context.run_date}")

    @override
    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {"newest": pl.col(self.freshness.column).cast(pl.Datetime("us")).max()}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        newest = values["newest"]
        if newest is None:
            return Verdict("failed", f"{self.freshness.column} has no value")
        age = max(datetime.combine(subject.context.run_date, time.max) - newest, timedelta())
        passed = age <= duration_parse(self.freshness.max_age) + timedelta(days=1)
        return Verdict.of(passed, f"newest value is {newest:%Y-%m-%d %H:%M}", age / timedelta(days=1))
