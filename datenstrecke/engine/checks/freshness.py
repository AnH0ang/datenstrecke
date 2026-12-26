from datetime import datetime, time, timedelta
from typing import Any

import polars as pl
from pydantic import Field

from datenstrecke.engine.checks.base import Check, Subject, Verdict
from datenstrecke.engine.durations import Duration, duration_parse
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import Strict


class Age(Strict):
    column: str
    max_age: Duration = Field(description="Such as 2d, counted back from the end of the run date")


class Freshness(Check):
    freshness: Age = Field(description="The newest value of a time column is recent enough")

    def key(self, context: Context, salt: str = "") -> str:
        return super().key(context, f"{salt}|{context.run_date}")

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {"newest": pl.col(self.freshness.column).cast(pl.Datetime("us")).max()}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        newest = values["newest"]
        if newest is None:
            return Verdict(False, f"{self.freshness.column} has no value")
        deadline = datetime.combine(subject.context.run_date, time.max)
        age = max(deadline - newest, timedelta())
        passed = age <= duration_parse(self.freshness.max_age) + timedelta(days=1)
        return Verdict(passed, f"newest value is {newest:%Y-%m-%d %H:%M}", age.total_seconds() / 86400)
