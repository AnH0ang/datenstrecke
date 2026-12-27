from typing import Any, override

import polars as pl
from pydantic import Field, model_validator

from datenstrecke.engine.checks.base import BaseCheck, Subject, Verdict
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import BaseSpec


class Expectation(BaseSpec):
    """Such as: at least 90% of the customers on the free plan are predicted to leave."""

    expr: str = Field(min_length=1, description="What is expected of a row, such as prediction = 'urgent'")
    where: str = Field(default="", description="The rows that it is expected of. Empty is every row")
    min: float | None = Field(default=None, ge=0, le=1, description="The smallest share of rows, such as 0.9")
    max: float | None = Field(default=None, ge=0, le=1)

    @model_validator(mode="after")
    def one_bound(self) -> "Expectation":
        if self.min is None and self.max is None:
            raise ValueError("Give min, max or both")
        return self


class Share(BaseCheck):
    share: Expectation = Field(description="An expression is true for a share of the rows of a segment")

    @override
    def rule(self, context: Context) -> str:
        # A row outside the segment is null, and counts neither way.
        segment = context.render(self.share.where or "TRUE")
        return f"CASE WHEN ({segment}) THEN COALESCE(({context.render(self.share.expr)}), FALSE) END"

    @override
    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {"rows": pl.col(computed).count(), "share": pl.col(computed).mean()}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        rows, share, bounds = values["rows"], values["share"], self.share
        if not rows:
            return Verdict("failed", "No row is in the segment")
        found = f"{share:.1%} of {rows:,} rows"
        if bounds.min is not None and share < bounds.min:
            return Verdict("failed", f"{found}, expected at least {bounds.min:.1%}", share)
        if bounds.max is not None and share > bounds.max:
            return Verdict("failed", f"{found}, expected at most {bounds.max:.1%}", share)
        return Verdict("passed", found, share)

    @override
    def violations(self, frame: pl.LazyFrame, context: Context) -> pl.LazyFrame:
        """The rows of the segment that are not as expected, or with only an upper bound, the ones that are."""
        wanted = "FALSE" if self.share.min is not None else "TRUE"
        return frame.sql(f"SELECT * FROM self WHERE ({self.rule(context)}) = {wanted}")
