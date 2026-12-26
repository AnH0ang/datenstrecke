from typing import Any

import polars as pl
from pydantic import Field

from datenstrecke.engine.checks.base import Check, Subject, Verdict


class Approval(Check):
    """A person decides. The executor asks for the decision, so there is nothing to compute."""

    approval: str = Field(description="The environment in which a person approves the new snapshot")

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        return Verdict(True, "" if self.required(subject.context.environment) else f"asked only in {self.approval}")

    def required(self, environment: str) -> bool:
        return environment == self.approval
