"""The predictions of a model beside the truth. Every metric, curve and table is computed from this."""

from dataclasses import dataclass, replace
from typing import Any, Self

import polars as pl

from datenstrecke.engine.learning.estimators import Task
from datenstrecke.engine.learning.model import Model


@dataclass(frozen=True)
class Judged:
    task: Task
    classes: list[Any]
    truth: Any
    predicted: Any
    scores: Any | None
    """The probability of every class, where the model gives them."""

    @classmethod
    def of(cls, model: Model, frame: pl.DataFrame, threshold: float | None = None) -> Self:
        """The model on labelled rows."""
        scores = model.scores(frame) if model.task == "classification" else None
        truth = frame.get_column(model.target).to_numpy()
        return cls(model.task, model.classes, truth, model.labels(frame, threshold), scores)

    @property
    def binary(self) -> bool:
        return len(self.classes) == 2

    @property
    def positive(self) -> Any:
        """Where the truth is the second of two classes."""
        return self.truth == self.classes[1]

    @property
    def wrong(self) -> Any:
        """Which predictions of a classifier are wrong, or how far off those of a regression are."""
        return self.truth != self.predicted if self.classes else abs(self.truth - self.predicted)

    def part(self, places: Any) -> Self:
        """The same for some of the rows."""
        scores = None if self.scores is None else self.scores[places]
        return replace(self, truth=self.truth[places], predicted=self.predicted[places], scores=scores)
