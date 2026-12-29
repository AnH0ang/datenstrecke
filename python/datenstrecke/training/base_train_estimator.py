from abc import ABC
from typing import Any

import polars as pl

from datenstrecke.context import Context
from datenstrecke.errors import DefinitionError
from datenstrecke.learning.balance import Balance
from datenstrecke.learning.estimators import weights_taken
from datenstrecke.learning.features import features_lost
from datenstrecke.learning.fitting import recipe_fit
from datenstrecke.learning.monotonic import Direction, monotonic_argument
from datenstrecke.learning.recipe import Member, Recipe
from datenstrecke.training.base_train import BaseTrain


class BaseTrainEstimator(BaseTrain, ABC):
    """Fits estimators by their import path, and prepares the rows for them."""

    weight: str | None = None
    balance: Balance | None = None
    monotonic: dict[str, Direction] = {}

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

    def settings_check(self, context: Context) -> None:
        if self.balance and self.learns() == "regression":
            raise DefinitionError("Only a classifier has classes to balance", field="balance")

    def reserved(self) -> list[str]:
        return [*super().reserved(), *([self.weight] if self.weight else [])]

    def recipe_of(self, members: list[Member], features: list[str]) -> Recipe:
        return Recipe(
            target=self.target, features=features, members=members, weight=self.weight, balance=self.balance,
            monotonic=self.monotonic, calibrate=self.calibrate, validation=self.rule, seed=self.seed,
        )  # fmt: skip

    def estimator_fit(self, recipe: Recipe, context: Context, rows: pl.DataFrame) -> Any:
        return recipe_fit(recipe, rows, self.learns())

    def unused(self, rows: pl.DataFrame, features: list[str]) -> list[str]:
        return features_lost(rows, features)
