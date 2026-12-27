"""Which rows a model learns from while it is measured, and which rows measure it."""

from typing import Annotated, Self

import polars as pl
from pydantic import Field, model_validator

from datenstrecke.engine.errors import StepError
from datenstrecke.engine.family import BaseSpec, unset
from datenstrecke.engine.learning.algorithms import Task
from datenstrecke.engine.learning.dividing import divide_groups, divide_random, divide_time

type Part = tuple[pl.DataFrame, pl.DataFrame]
"""The rows that a model learns from, and the rows that measure it."""


class Validation(BaseSpec):
    """How the metrics of a version are measured, when no dataset is wired to the input `validation`."""

    holdout: Annotated[float, Field(gt=0, lt=1)] | None = None
    folds: Annotated[int, Field(ge=2, le=20)] | None = None
    by: list[str] = Field(
        default=[], exclude_if=unset, description="Rows with the same key are either learned from or measured on"
    )
    order: str | None = Field(
        default=None, exclude_if=unset, description="A column with the time. The model is measured on later rows"
    )

    @model_validator(mode="after")
    def one_way(self) -> Self:
        if (self.holdout is None) == (self.folds is None):
            raise ValueError("Give one of holdout or folds")
        if self.by and self.order:
            raise ValueError("Give one of by or order")
        return self

    @property
    def columns(self) -> list[str]:
        """What says how rows are divided. It tells nothing about new rows, so it is no feature by itself."""
        return [*self.by, *([self.order] if self.order else [])]

    def once(self) -> Self:
        """The same rule with a single part."""
        return self.model_copy(update={"holdout": self.holdout or 0.2, "folds": None})

    def folded(self, folds: int) -> Self:
        """The same rule with folds."""
        return self.model_copy(update={"holdout": None, "folds": self.folds or folds})

    def divide(self, rows: pl.DataFrame, target: str, task: Task, seed: int) -> list[Part]:
        labels, classes = rows[target].to_numpy(), task == "classification"
        if self.order:
            found = divide_time(rows[self.order], holdout=self.holdout, folds=self.folds)
        elif self.by:
            keys = rows.select(pl.struct(self.by).rank("dense")).to_series().to_numpy()
            found = divide_groups(keys, labels, holdout=self.holdout, folds=self.folds, classes=classes, seed=seed)
        else:
            found = divide_random(labels, holdout=self.holdout, folds=self.folds, classes=classes, seed=seed)
        if not all(len(side) for part in found for side in part):
            raise StepError(f"{self.order} has too few different values to divide the rows by it")
        return [(rows[rest], rows[held]) for rest, held in found]
