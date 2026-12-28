"""The predictions of a model beside the truth. Every metric, curve and table is computed from this."""

from dataclasses import dataclass, replace
from functools import cached_property
from typing import Any, Self

import polars as pl

from datenstrecke.engine.errors import StepError
from datenstrecke.engine.learning.interval import ENDS
from datenstrecke.engine.learning.model import Model


@dataclass(frozen=True)
class Answers:
    """What a model says about labelled rows, next to the truth."""

    model: Model
    rows: pl.DataFrame
    """The rows with the columns that a prediction adds."""
    recorded: bool = False
    """The predictions were in the rows already. An earlier version may have made them, before the truth was known."""

    @classmethod
    def of(cls, model: Model, rows: pl.DataFrame, threshold: float | None = None) -> Self:
        if model.timeline:
            from datenstrecke.engine.learning.forecasting.replaying import replay

            # Each row is forecast from what was known before it.
            return cls(model, replay(model, rows))
        return cls(model, model.predict(rows, threshold))

    @classmethod
    def read(cls, model: Model, rows: pl.DataFrame, threshold: float | None = None) -> Self:
        """What the rows say was predicted for them, by this version or by an earlier one.

        With a threshold, the second of two classes counts as predicted from this probability on.
        """
        # An earlier version need not have given a range.
        needed = [name for name in model.added() if name not in ENDS]
        missing = [name for name in needed if name not in rows.columns]
        if missing:
            raise StepError(f"The rows bring no predictions along: they have no column {', '.join(missing)}")
        types = {name: dtype for name, dtype in model.added().items() if name in rows.columns}
        rows = rows.with_columns(pl.col(name).cast(dtype) for name, dtype in types.items()).drop_nulls(needed)
        if threshold is not None and len(model.classes) == 2:
            names = pl.Series(model.classes)
            likely = (rows["probability"] >= threshold).cast(pl.Int64)
            rows = rows.with_columns(names.gather(likely).alias("prediction"))
        return cls(model, rows, recorded=True)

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

    @cached_property
    def outputs(self) -> Any:
        """The same as `Model.outputs`, but from what stands in the rows."""
        if self.model.task in ("regression", "forecasting"):
            return self.predicted.astype(float).reshape(-1, 1)
        if self.scores is None:
            return self.model.outputs(self.rows)
        return self.scores[:, 1:] if self.binary else self.scores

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
