from typing import Any

from pydantic import Field, model_validator

from datenstrecke.engine.checks.base import BaseCheck, Subject
from datenstrecke.engine.checks.bounds import Bounds, Range, Verdict, figure
from datenstrecke.engine.family import BaseSpec, unset


class MetricWarning(Range):
    min_delta: float | None = None


class MetricBound(BaseSpec):
    name: str = Field(description="Such as roc_auc")
    min: float | None = None
    max: float | None = None
    min_delta: float | None = Field(default=None, description="Smallest change against the current version")
    warn: MetricWarning | None = Field(
        default=None, exclude_if=unset, description="Closer bounds, from which it only warns"
    )

    @model_validator(mode="after")
    def one_bound(self) -> "MetricBound":
        if self.min is None and self.max is None and self.min_delta is None:
            raise ValueError("Give min, max or min_delta")
        return self


class Metric(BaseCheck):
    metric: MetricBound = Field(description="A model metric meets a bound")

    def bounds(self) -> Bounds:
        return self.bounds_after(None)

    def bounds_after(self, current: float | None) -> Bounds:
        """With the metric of the current version, the smallest change is a bound like the others."""
        bound, warn = self.metric, self.metric.warn or MetricWarning()
        return Bounds(min=lowest(bound, current), max=bound.max, warn_min=lowest(warn, current), warn_max=warn.max)

    def reference(self) -> str | None:
        compared = [self.metric.min_delta, self.metric.warn and self.metric.warn.min_delta]
        return "previous" if any(delta is not None for delta in compared) else None

    def about(self) -> str:
        return self.metric.name

    def verdict(self, values: dict[str, Any], subject: Subject) -> Verdict:
        bound = self.metric
        if bound.name not in subject.metrics:
            return Verdict("failed", f"No metric {bound.name}. Available: {', '.join(subject.metrics) or 'none'}")
        value, current = subject.metrics[bound.name], subject.current_metrics.get(bound.name)
        compared = self.reference() and current is not None
        beside = f", the current version has {figure(current)}" if compared else ""
        return self.bounds_after(current).judge(value, lambda text: f"{bound.name} is {text}{beside}", figure)


def lowest(bound: MetricBound | MetricWarning, current: float | None) -> float | None:
    """The larger one of the smallest value and the current version with the smallest change."""
    changed = None if current is None or bound.min_delta is None else current + bound.min_delta
    return max((low for low in (bound.min, changed) if low is not None), default=None)
