from typing import Any, override

import polars as pl
from pydantic import Field, NonNegativeInt, model_validator

from datenstrecke.engine.checks.base import BaseCheck, Subject, Verdict
from datenstrecke.engine.family import BaseSpec


class Bounds(BaseSpec):
    min: NonNegativeInt | None = None
    max: NonNegativeInt | None = None

    @model_validator(mode="after")
    def one_bound(self) -> "Bounds":
        if self.min is None and self.max is None:
            raise ValueError("Give min, max or both")
        return self


class RowCount(BaseCheck):
    row_count: Bounds = Field(description="The row count is within bounds")

    @override
    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {"rows": pl.len()}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        rows, bounds = values["rows"], self.row_count
        if bounds.min is not None and rows < bounds.min:
            return Verdict("failed", f"{rows:,} rows, expected at least {bounds.min:,}", rows)
        if bounds.max is not None and rows > bounds.max:
            return Verdict("failed", f"{rows:,} rows, expected at most {bounds.max:,}", rows)
        return Verdict("passed", f"{rows:,} rows", rows)
