from typing import Any

import polars as pl
from pydantic import Field, NonNegativeInt, model_validator

from datenstrecke.engine.checks.base import BaseCheck, Subject
from datenstrecke.engine.checks.bounds import Bounds, Verdict, counted, figure
from datenstrecke.engine.family import BaseSpec, unset


class RowRange(BaseSpec):
    min: NonNegativeInt | None = None
    max: NonNegativeInt | None = None


class RowBound(RowRange):
    warn: RowRange | None = Field(default=None, exclude_if=unset, description="Closer bounds, from which it only warns")

    @model_validator(mode="after")
    def one_bound(self) -> "RowBound":
        if self.min is None and self.max is None:
            raise ValueError("Give min, max or both")
        return self


class RowCount(BaseCheck):
    row_count: RowBound = Field(description="The row count is within bounds")

    def bounds(self) -> Bounds:
        bound, warn = self.row_count, self.row_count.warn or RowRange()
        return Bounds(min=bound.min, max=bound.max, warn_min=warn.min, warn_max=warn.max)

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {"rows": pl.len()}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        rows = values["rows"]
        return self.bounds().judge(rows, lambda _: counted(rows, "row", "rows"), figure)
