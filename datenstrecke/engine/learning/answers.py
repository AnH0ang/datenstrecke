from dataclasses import dataclass
from functools import cached_property
from typing import Any

import polars as pl

from datenstrecke.engine.learning.model import Model


@dataclass(frozen=True)
class Answers:
    """What a model says about labelled rows, next to the truth."""

    model: Model
    rows: pl.DataFrame
    """The rows with the columns that a prediction adds."""

    @classmethod
    def of(cls, model: Model, rows: pl.DataFrame) -> "Answers":
        return cls(model, model.predict(rows))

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
