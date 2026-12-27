"""The predictions of a model beside the truth. Every metric, curve and table is computed from this."""

from dataclasses import dataclass, replace
from functools import cached_property
from typing import Any, Self

import polars as pl

from datenstrecke.engine.learning.model import Model


@dataclass(frozen=True)
class Answers:
    """What a model says about labelled rows, next to the truth."""

    model: Model
    rows: pl.DataFrame
    """The rows with the columns that a prediction adds."""

    @classmethod
    def of(cls, model: Model, rows: pl.DataFrame, threshold: float | None = None) -> Self:
        return cls(model, model.predict(rows, threshold))

    @cached_property
    def truth(self) -> Any:
        return self.rows[self.model.target].to_numpy()

    @cached_property
    def predicted(self) -> Any:
        return self.rows["prediction"].to_numpy()

    @cached_property
    def scores(self) -> Any | None:
        """The probability of every class, where the estimator gives them."""
        import numpy as np

        names = [name for name in self.model.added() if name.startswith("probability")]
        found = self.rows.select(names).to_numpy()
        if not names:
            return None
        # The probabilities of an estimator that works in Float32 are a little off one in sum.
        return np.hstack([1 - found, found]) if len(names) == 1 else found / found.sum(axis=1, keepdims=True)

    @property
    def binary(self) -> bool:
        return len(self.model.classes) == 2

    @property
    def positive(self) -> Any:
        """Where the truth is the second of two classes."""
        return self.truth == self.model.classes[1]

    @property
    def wrong(self) -> Any:
        """Which predictions of a classifier are wrong, or how far off those of a regression are."""
        return self.truth != self.predicted if self.model.classes else abs(self.truth - self.predicted)

    def part(self, places: pl.Series) -> Self:
        """The same for some of the rows."""
        return replace(self, rows=self.rows.filter(places))
