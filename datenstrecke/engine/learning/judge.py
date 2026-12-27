from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import polars as pl

from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.learning.answers import Answers
from datenstrecke.engine.learning.metrics import MINIMIZED, metrics_measure
from datenstrecke.engine.steps.loading import measure_of, step_load


@dataclass(frozen=True)
class Judge:
    """Measures models by the usual metrics and by functions of the project, and says which model is better."""

    metric: str
    """The one that decides."""
    functions: dict[str, Callable[[pl.DataFrame], float]] = field(default_factory=dict)
    losses: frozenset[str] = frozenset()
    """The functions of which less is better."""

    @classmethod
    def load(cls, root: Path | None, metric: str, references: list[str]) -> "Judge":
        """`references` are functions as `module:function`. The metric may be one of them."""
        functions, losses = {}, set()
        for reference in references:
            try:
                function = step_load(root, reference)
            except DefinitionError as error:
                raise DefinitionError(error.message, field="metric") from error
            name = reference.split(":")[1]
            functions[name] = function
            if measure_of(function, reference).loss:
                losses.add(name)
        return cls(metric.rsplit(":", maxsplit=1)[-1], functions, frozenset(losses))

    @property
    def minimized(self) -> frozenset[str]:
        """The metrics of which less is better."""
        return MINIMIZED | self.losses

    @property
    def minimize(self) -> bool:
        return self.metric in self.minimized

    def measure(self, answers: Answers) -> dict[str, float]:
        return metrics_measure(answers) | {
            name: float(function(answers.rows)) for name, function in self.functions.items()
        }

    def value(self, metrics: dict[str, float]) -> float:
        if self.metric not in metrics:
            raise DefinitionError(f"No metric {self.metric}. Available: {', '.join(metrics)}", field="metric")
        return metrics[self.metric]

    def rank(self, metrics: dict[str, float]) -> float:
        """A number by which the best model comes first."""
        return self.value(metrics) if self.minimize else -self.value(metrics)
