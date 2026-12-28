import math
from dataclasses import replace
from statistics import median
from typing import Any, Literal, Self

import polars as pl
from pydantic import Field, model_validator

from datenstrecke.engine.checks.base import BaseCheck, Subject
from datenstrecke.engine.checks.bounds import Bounds, Verdict, counted, figure
from datenstrecke.engine.checks.statistic import measured, numbers_need
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import BaseSpec, unset
from datenstrecke.engine.history import KEPT

LEAST = 8
"""With eight builds, one normal value in thirty looks unusual. With five, it is one in ten."""


class Habit(BaseSpec):
    """Such as: the number of rows is about the same as in the last builds."""

    name: Literal["rows", "min", "max", "mean", "median", "sum", "std", "distinct"] = Field(
        description="The number of rows, or a statistic of a column"
    )
    column: str | None = Field(default=None, description="For every name but rows")
    builds: int = Field(default=30, ge=LEAST, le=KEPT, description="From how many of the last builds it learns")
    spread: float = Field(
        default=6, gt=0, description="How far from their median a value may lie, as a multiple of their usual distance"
    )
    warn: float | None = Field(
        default=None, exclude_if=unset, gt=0, description="A smaller multiple, from which it only warns"
    )
    min_change: float = Field(default=0.01, ge=0, description="A smaller change, as a share of the median, is usual")

    @model_validator(mode="after")
    def complete(self) -> Self:
        if (self.name == "rows") != (self.column is None):
            raise ValueError("Every name but rows needs a column")
        if self.warn is not None and self.warn > self.spread:
            raise ValueError("`warn` has to be smaller than `spread`, or it never warns")
        return self

    @property
    def title(self) -> str:
        return f"{self.name} of {self.column}" if self.column else self.name


class Usual(BaseCheck):
    usual: Habit = Field(description="The row count or a statistic is about the same as in the last builds")

    def label(self) -> str:
        return f"usual: {self.usual.title}"

    def key(self, context: Context, salt: str = "") -> str:
        # What is usual on a branch says nothing about the environment that the snapshot reaches next.
        return super().key(context, f"{salt}|{context.environment}")

    def learns(self) -> int:
        return self.usual.builds

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        habit = self.usual
        return {"value": measured(habit.column, habit.name) if habit.column else pl.len()}

    def trial(self, subject: Subject) -> None:
        if self.usual.column:
            numbers_need(subject.frame, self.usual.column, self.usual.name)

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        habit, value = self.usual, values["value"]
        if value is None or not math.isfinite(value):
            return Verdict("failed", f"There is no {habit.title}. The column has too few values, or infinite ones")

        def found(text: str) -> str:
            return f"{habit.title} is {text}" if habit.column else counted(value, "row", "rows")

        before = [build.value(habit.name, habit.column) for build in subject.history[-habit.builds :]]
        known = [number for number in before if number is not None]
        if len(known) < LEAST:
            detail = f"{found(figure(value))}, too few builds to compare with yet: {len(known)} of {LEAST}"
            return Verdict("passed", detail, value)
        bounds, middle = self.around(known), f"the median of the last {len(known)} builds is {figure(median(known))}"
        verdict = bounds.judge(value, lambda text: f"{found(text)}, {middle}", figure)
        least, most = bounds.expected
        if verdict.status == "failed" or least is None or most is None:
            return verdict
        return replace(verdict, detail=f"{verdict.detail}, expected {figure(least)} to {figure(most)}")

    def around(self, known: list[float]) -> Bounds:
        """The median and the median distance from it. A few odd builds move neither of them."""
        habit, middle = self.usual, median(known)
        distance = median(abs(number - middle) for number in known)
        least = habit.min_change * abs(middle)
        reach = max(habit.spread * distance, least)
        near = reach if habit.warn is None else max(habit.warn * distance, least)
        # A count is never negative.
        floor = 0 if habit.name in ("rows", "distinct") else -math.inf
        warn = {} if habit.warn is None else {"warn_min": max(middle - near, floor), "warn_max": middle + near}
        return Bounds(min=max(middle - reach, floor), max=middle + reach, **warn)
