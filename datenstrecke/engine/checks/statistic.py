import math
from typing import Any, Literal, Self

import polars as pl
from pydantic import Field, model_validator

from datenstrecke.engine.checks.base import BaseCheck, Subject
from datenstrecke.engine.checks.bounds import Bounds, Range, Verdict, figure
from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.family import BaseSpec, unset
from datenstrecke.engine.statistics import decimal


class ColumnBound(BaseSpec):
    """Such as: the mean amount lies between 20 and 80."""

    column: str
    name: Literal["min", "max", "mean", "median", "sum", "std", "quantile", "distinct"] = Field(
        description="The statistic. distinct is the number of distinct values, and fits any column"
    )
    quantile: float | None = Field(default=None, ge=0, le=1, description="For quantile: such as 0.95")
    min: float | None = None
    max: float | None = None
    warn: Range | None = Field(default=None, exclude_if=unset, description="Closer bounds, from which it only warns")

    @model_validator(mode="after")
    def complete(self) -> Self:
        if self.min is None and self.max is None:
            raise ValueError("Give min, max or both")
        if (self.name == "quantile") != (self.quantile is not None):
            raise ValueError("Give `quantile` a share, such as 0.95, and only for the statistic of this name")
        return self

    @property
    def title(self) -> str:
        return f"{self.quantile or ''} {self.name} of {self.column}".strip()


class Statistic(BaseCheck):
    statistic: ColumnBound = Field(description="A statistic of a column is within bounds")

    def label(self) -> str:
        return f"statistic: {self.statistic.title}"

    def bounds(self) -> Bounds:
        bound, warn = self.statistic, self.statistic.warn or Range()
        return Bounds(min=bound.min, max=bound.max, warn_min=warn.min, warn_max=warn.max)

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        bound = self.statistic
        return {"value": measured(bound.column, bound.name, bound.quantile)}

    def trial(self, subject: Subject) -> None:
        numbers_need(subject.frame, self.statistic.column, self.statistic.name)

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        title, value = self.statistic.title, values["value"]
        if value is None or not math.isfinite(value):
            return Verdict("failed", f"There is no {title}. The column has too few values, or infinite ones")
        return self.bounds().judge(value, lambda text: f"{title} is {text}", figure)

    def violations(self, subject: Subject) -> pl.LazyFrame | None:
        """The rows below the smallest value or above the largest one that is allowed. A mean has no such rows."""
        bounds, name, number = self.bounds(), self.statistic.name, decimal(self.statistic.column)
        # The rows between both bounds break the closer one, which warns.
        least = bounds.min if bounds.warn_min is None else bounds.warn_min
        most = bounds.max if bounds.warn_max is None else bounds.warn_max
        if name == "min" and least is not None:
            return subject.frame.filter(number < least)
        if name == "max" and most is not None:
            return subject.frame.filter(number > most)
        return None


def measured(column: str, name: str, quantile: float | None = None) -> pl.Expr:
    """A statistic of a column. What is null or no number does not count."""
    if name == "distinct":
        return pl.col(column).drop_nulls().n_unique()
    if quantile is not None:
        return decimal(column).quantile(quantile, "linear")
    return getattr(decimal(column), name)()


def numbers_need(frame: pl.LazyFrame, column: str, name: str) -> None:
    dtype = frame.collect_schema()[column]
    if name != "distinct" and not dtype.is_numeric():
        raise DefinitionError(f"{column} is {dtype}, and only numbers have the statistic {name}")
