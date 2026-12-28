from typing import Any

import polars as pl
from pydantic import Field, model_validator

from datenstrecke.engine.checks.base import BaseCheck, Subject
from datenstrecke.engine.checks.bounds import Bounds, Range, Verdict, percent
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import BaseSpec, unset


class Expectation(BaseSpec):
    """Such as: at least 90% of the customers on the free plan are predicted to leave."""

    expr: str = Field(min_length=1, description="What is expected of a row, such as prediction = 'urgent'")
    where: str = Field(default="", description="The rows that it is expected of. Empty is every row")
    min: float | None = Field(default=None, ge=0, le=1, description="The smallest share of rows, such as 0.9")
    max: float | None = Field(default=None, ge=0, le=1)
    warn: Range | None = Field(default=None, exclude_if=unset, description="Closer bounds, from which it only warns")

    @model_validator(mode="after")
    def one_bound(self) -> "Expectation":
        if self.min is None and self.max is None:
            raise ValueError("Give min, max or both")
        return self


class Share(BaseCheck):
    share: Expectation = Field(description="An expression is true for a share of the rows of a segment")

    def bounds(self) -> Bounds:
        bound, warn = self.share, self.share.warn or Range()
        return Bounds(min=bound.min, max=bound.max, warn_min=warn.min, warn_max=warn.max)

    def rule(self, context: Context) -> str:
        # A row outside the segment is null, and counts neither way.
        segment = context.render(self.share.where or "TRUE")
        return f"CASE WHEN ({segment}) THEN COALESCE(({context.render(self.share.expr)}), FALSE) END"

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {"rows": pl.col(computed).count(), "share": pl.col(computed).mean()}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        rows, share = values["rows"], values["share"]
        if not rows:
            return Verdict("failed", "No row is in the segment")
        return self.bounds().judge(share, lambda text: f"{text} of {rows:,} rows", percent)

    def violations(self, subject: Subject) -> pl.LazyFrame:
        """The rows of the segment that are not as expected, or with only an upper bound, the ones that are."""
        bounds = self.bounds()
        wanted = "TRUE" if bounds.min is None and bounds.warn_min is None else "FALSE"
        return subject.frame.sql(f"SELECT * FROM self WHERE ({self.rule(subject.context)}) = {wanted}")
