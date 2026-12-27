from typing import Any, override

from pydantic import Field, model_validator

from datenstrecke.engine.checks.base import BaseCheck, Subject, Verdict
from datenstrecke.engine.family import BaseSpec


class MetricBound(BaseSpec):
    name: str = Field(description="Such as roc_auc")
    min: float | None = None
    max: float | None = None
    min_delta: float | None = Field(default=None, description="Smallest change against the current version")

    @model_validator(mode="after")
    def one_bound(self) -> "MetricBound":
        if self.min is None and self.max is None and self.min_delta is None:
            raise ValueError("Give min, max or min_delta")
        return self


class Metric(BaseCheck):
    metric: MetricBound = Field(description="A model metric meets a bound")

    @override
    def reference(self) -> str | None:
        return "previous" if self.metric.min_delta is not None else None

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        bound = self.metric
        if bound.name not in subject.metrics:
            return Verdict("failed", f"No metric {bound.name}. Available: {', '.join(subject.metrics) or 'none'}")
        value, current = subject.metrics[bound.name], subject.current_metrics.get(bound.name)
        shown = f"{bound.name} is {value:.4g}"
        if bound.min is not None and value < bound.min:
            return Verdict("failed", f"{shown}, expected at least {bound.min:g}", value)
        if bound.max is not None and value > bound.max:
            return Verdict("failed", f"{shown}, expected at most {bound.max:g}", value)
        if bound.min_delta is not None and current is not None and value - current < bound.min_delta:
            return Verdict("failed", f"{shown}, the current version has {current:.4g}", value)
        return Verdict("passed", shown, value)
