from datetime import datetime, time, timedelta
from typing import Any

import polars as pl
from pydantic import Field

from datenstrecke.checks.base import BaseCheck, Subject
from datenstrecke.checks.bounds import Bounds, Verdict
from datenstrecke.core.durations import Duration, duration_parse
from datenstrecke.core.expressions import Context
from datenstrecke.core.family import BaseSpec, unset


class Age(BaseSpec):
    column: str
    max_age: Duration = Field(description="Such as 2d, counted back from the end of the run date")
    warn: Duration | None = Field(default=None, exclude_if=unset, description="A smaller age, from which it only warns")


class Freshness(BaseCheck):
    freshness: Age = Field(description="The newest value of a time column is recent enough")

    def bounds(self) -> Bounds:
        """In days before the end of the run date, which itself is one of them."""
        most, warn = self.freshness.max_age, self.freshness.warn
        return Bounds(max=days(most) + 1, warn_max=None if warn is None else days(warn) + 1)

    def key(self, context: Context, salt: str = "") -> str:
        return super().key(context, f"{salt}|{context.run_date}")

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {"newest": pl.col(self.freshness.column).cast(pl.Datetime("us")).max()}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        newest = values["newest"]
        if newest is None:
            return Verdict("failed", f"{self.freshness.column} has no value")
        age = max(datetime.combine(subject.context.run_date, time.max) - newest, timedelta())
        found = f"newest value is {newest:%Y-%m-%d %H:%M}"
        return self.bounds().judge(
            age / timedelta(days=1), lambda _: found, lambda most, _: f"{most - 1:g} days before the run date"
        )


def days(age: Duration) -> float:
    return duration_parse(age) / timedelta(days=1)
