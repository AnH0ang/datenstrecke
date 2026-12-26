from typing import Any

import polars as pl
from pydantic import Field, model_validator

from datenstrecke.engine.checks.base import Check, Subject, Verdict
from datenstrecke.engine.family import Strict


class MetricBound(Strict):
    name: str = Field(description="Such as roc_auc")
    min: float | None = None
    max: float | None = None
    min_delta: float | None = Field(default=None, description="Smallest change against the current version")

    @model_validator(mode="after")
    def one_bound(self) -> "MetricBound":
        if self.min is None and self.max is None and self.min_delta is None:
            raise ValueError("Give min, max or min_delta")
        return self


class Metric(Check):
    metric: MetricBound = Field(description="A model metric meets a bound")

    def reference(self) -> str | None:
        return "previous" if self.metric.min_delta is not None else None

    def aggregate(self, computed: str) -> dict[str, pl.Expr]:
        return {}

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        bound = self.metric
        if bound.name not in subject.metrics:
            return Verdict(False, f"No metric {bound.name}. Available: {', '.join(subject.metrics) or 'none'}")
        value = subject.metrics[bound.name]
        shown = f"{bound.name} is {value:.4g}"
        if bound.min is not None and value < bound.min:
            return Verdict(False, f"{shown}, expected at least {bound.min:g}", value)
        if bound.max is not None and value > bound.max:
            return Verdict(False, f"{shown}, expected at most {bound.max:g}", value)
        current = subject.current_metrics.get(bound.name)
        if bound.min_delta is not None and current is not None and value - current < bound.min_delta:
            return Verdict(False, f"{shown}, the current version has {current:.4g}", value)
        return Verdict(True, shown, value)
