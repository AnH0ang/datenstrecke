from typing import Any, Literal

import polars as pl

from datenstrecke.context import Context
from datenstrecke.errors import DefinitionError, suggest
from datenstrecke.learning.algorithms import BY_ESTIMATOR, Task
from datenstrecke.learning.contest import Contest
from datenstrecke.learning.estimators import (
    BOOSTERS,
    estimator_class,
    estimator_defaults,
    package_of,
    task_of,
)
from datenstrecke.learning.recipe import Member, Recipe
from datenstrecke.learning.tuning import Space, space_parse
from datenstrecke.training.base_train_estimator import BaseTrainEstimator


class Train(BaseTrainEstimator):
    """Fits an estimator by its import path, and prepares each column for it."""

    type: Literal["train"] = "train"
    estimator: str
    """The import path of a class that is compatible with scikit-learn."""
    params: dict[str, Any] = {}

    def learns(self) -> Task:
        return task_of(estimator_class(self.estimator)())

    @property
    def space(self) -> dict[str, Space]:
        """What the search tries: the space of the transform, or the usual one for the estimator."""
        algorithm = BY_ESTIMATOR.get(self.estimator)
        usual = (
            {name: values for name, values in algorithm.space.items() if name not in self.params} if algorithm else {}
        )
        return (self.tune.space if self.tune else {}) or space_parse(usual)

    def settings_check(self, context: Context) -> None:
        super().settings_check(context)
        estimator = estimator_class(self.estimator)()
        known = self.params if package_of(self.estimator) in BOOSTERS else estimator.get_params()
        for name in self.params:
            if name not in known:
                message = f"{type(estimator).__name__} has no parameter {name}{suggest(name, known)}"
                raise DefinitionError(message, field=f"params.{name}")
        if self.tune and not self.space:
            message = f"There are no usual values for {type(estimator).__name__}. Say in `space` what to try"
            raise DefinitionError(message, field="tune")
        self.members_check([self.member({})])

    def member(self, params: dict[str, Any]) -> Member:
        algorithm = BY_ESTIMATOR.get(self.estimator)
        name = (algorithm and algorithm.name) or self.estimator.split(".")[-1]
        fixed = estimator_defaults(self.estimator, self.seed)
        return Member(name=name, estimator=self.estimator, params=params, fixed=fixed)

    def recipe(self, features: list[str], context: Context) -> Recipe:
        return self.recipe_of([self.member(self.params)], features)

    def compete(self, contest: Contest, recipe: Recipe, rows: pl.DataFrame) -> None:
        assert self.tune
        contest.enter(recipe, self.space, self.tune.trials, self.tune.seconds)
