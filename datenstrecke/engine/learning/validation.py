"""Which rows a model learns from while it is measured, and which rows measure it."""

from typing import Annotated, Any, Self

import polars as pl
from pydantic import Field, model_validator

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.learning.estimators import Task


class Validation(BaseSpec):
    """How the metrics of a version are measured, when no dataset is wired to the input `validation`."""

    holdout: Annotated[float, Field(gt=0, lt=1)] | None = None
    folds: Annotated[int, Field(ge=2, le=20)] | None = None

    @model_validator(mode="after")
    def one_way(self) -> Self:
        if (self.holdout is None) == (self.folds is None):
            raise ValueError("Give one of holdout or folds")
        return self

    def divide(self, labels: pl.Series, task: Task, seed: int) -> Any:
        """Row numbers to learn from and to measure on, with the same share of each class where that is possible."""
        from sklearn.model_selection import KFold, StratifiedKFold, train_test_split

        if self.folds:
            kind = StratifiedKFold if task == "classification" else KFold
            folds = kind(self.folds, shuffle=True, random_state=seed)
            return folds.split(labels.to_numpy(), labels.to_numpy())
        alone = labels.value_counts()["count"].min() == 1
        stratify = labels.to_numpy() if task == "classification" and not alone else None
        return [train_test_split(range(len(labels)), test_size=self.holdout, random_state=seed, stratify=stratify)]
