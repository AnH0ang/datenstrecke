from abc import ABC
from typing import Any, Literal

import polars as pl
from pydantic import Field, PositiveInt

from datenstrecke.engine.errors import DefinitionError, column_missing
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.family import unset
from datenstrecke.engine.learning.algorithms import Algorithm
from datenstrecke.engine.learning.balance import Balance
from datenstrecke.engine.learning.columns import Preparation, columns_of
from datenstrecke.engine.learning.estimators import BOOSTERS, package_of, weights_taken
from datenstrecke.engine.learning.fitting import recipe_fit
from datenstrecke.engine.learning.monotonic import Direction, monotonic_argument
from datenstrecke.engine.learning.recipe import Member, Recipe
from datenstrecke.engine.learning.stopping import TREES
from datenstrecke.engine.transforms.base_train import BaseTrain


class BaseTrainEstimator(BaseTrain, ABC):
    """Fits estimators by their import path, and prepares the rows for them."""

    prepare: dict[str, Preparation] = Field(
        default={},
        exclude_if=unset,
        description="How single features become numbers. A feature that is not named here is prepared by its type",
    )
    select: PositiveInt | Literal["useful"] | None = Field(
        default=None,
        exclude_if=unset,
        description="Learns from the best columns only: from so many, or from those that say more than chance (useful)",
    )
    early_stopping: PositiveInt | None = Field(
        default=None,
        exclude_if=unset,
        description="Boosted trees stop to grow when so many more of them do no better on rows that are held out",
    )
    weight: str | None = Field(
        default=None, exclude_if=unset, description="A column that says how much each row counts. It is no feature"
    )
    balance: Balance | None = Field(
        default=None,
        exclude_if=unset,
        description="Gives rare classes the weight of frequent ones, or more rows. Metrics stay as they are",
    )
    monotonic: dict[str, Direction] = Field(
        default={},
        exclude_if=unset,
        description="Features with which the prediction may only rise (increasing) or only fall (decreasing)",
    )

    def members_check(self, members: list[Member]) -> None:
        """Raise an error when an estimator cannot do what the settings ask for."""
        for member in members:
            name = member.estimator.split(".")[-1]
            if (self.weight or self.balance == "weights") and not weights_taken(member.estimator):
                field = "weight" if self.weight else "balance"
                raise DefinitionError(f"{name} counts every row the same and takes no weights", field=field)
            if self.monotonic and not monotonic_argument(member.estimator):
                message = f"{name} cannot keep a feature monotonic. Choose one that is made of trees"
                raise DefinitionError(message, field="monotonic")

    def space_usual(self, algorithm: Algorithm) -> dict[str, Any]:
        """What a search tries for an algorithm. It leaves the number of trees to early stopping."""
        found = set(TREES.values()) if self.early_stopping and package_of(algorithm.estimator) in BOOSTERS else set()
        return {name: values for name, values in algorithm.space.items() if name not in found}

    def settings_check(self, context: Context, schema: pl.Schema, features: list[str]) -> None:
        for name, way in self.prepare.items():
            if name not in schema:
                raise DefinitionError(column_missing(name, schema.names()), field=f"prepare.{name}")
            if name not in features:
                raise DefinitionError(f"{name} is no feature of the model", field=f"prepare.{name}")
            way.check(name, schema[name])
        if self.balance == "smote" and any(way.encode == "native" for way in self.prepare.values()):
            message = "SMOTE makes up rows between two others, and nothing lies between two categories. Use oversample"
            raise DefinitionError(message, field="balance")
        if self.weight and self.weight not in schema:
            raise DefinitionError(column_missing(self.weight, schema.names()), field="weight")
        if self.weight and not schema[self.weight].is_numeric():
            raise DefinitionError(f"{self.weight} is {schema[self.weight]} and no number", field="weight")
        if self.balance and self.learns() == "regression":
            raise DefinitionError("Only a classifier has classes to balance", field="balance")
        for name in self.monotonic:
            if name not in features:
                raise DefinitionError(f"{name} is no feature of the model", field=f"monotonic.{name}")
            [column] = columns_of([name], schema, self.prepare)
            if column.kind != "number":
                message = f"{name} is read as {column.kind}, and only a number rises or falls"
                raise DefinitionError(message, field=f"monotonic.{name}")

    def reserved(self) -> list[str]:
        return [*super().reserved(), *([self.weight] if self.weight else [])]

    def recipe_of(self, members: list[Member], features: list[str]) -> Recipe:
        return Recipe(
            target=self.target, features=features, members=members, prepare=self.prepare, select=self.select,
            early_stopping=self.early_stopping, weight=self.weight, balance=self.balance, monotonic=self.monotonic,
            calibrate=self.calibrate, validation=self.rule, seed=self.seed,
        )  # fmt: skip

    def estimator_fit(self, recipe: Recipe, context: Context, rows: pl.DataFrame) -> Any:
        return recipe_fit(recipe, rows, self.learns())
