from typing import Any

import polars as pl
from pydantic import Field, NonNegativeInt, model_validator

from datenstrecke.engine.checks.base import Check, Subject, Verdict
from datenstrecke.engine.family import Strict


class Bounds(Strict):
    min: NonNegativeInt | None = None
    max: NonNegativeInt | None = None

    @model_validator(mode="after")
    def one_bound(self) -> "Bounds":
        if self.min is None and self.max is None:
            raise ValueError("Give min, max or both")
        return self


class RowCount(Check):
    row_count: Bounds = Field(description="The row count is within bounds")

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {"rows": pl.len()}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        rows, bounds = int(values["rows"]), self.row_count
        if bounds.min is not None and rows < bounds.min:
            return Verdict(False, f"{rows:,} rows, expected at least {bounds.min:,}", float(rows))
        if bounds.max is not None and rows > bounds.max:
            return Verdict(False, f"{rows:,} rows, expected at most {bounds.max:,}", float(rows))
        return Verdict(True, f"{rows:,} rows", float(rows))
