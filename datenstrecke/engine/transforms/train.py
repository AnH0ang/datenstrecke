from typing import Any, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.errors import DefinitionError, suggest
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.learning.algorithms import BY_ESTIMATOR, Task, estimator_options
from datenstrecke.engine.learning.contest import Contest
from datenstrecke.engine.learning.estimators import (
    BOOSTERS,
    estimator_class,
    estimator_defaults,
    package_of,
    task_of,
)
from datenstrecke.engine.learning.recipe import Member, Recipe
from datenstrecke.engine.learning.tuning import Space, space_parse
from datenstrecke.engine.transforms.base_train_estimator import BaseTrainEstimator


class Train(BaseTrainEstimator):
    """Fits an estimator by its import path, and prepares each column for it."""

    type: Literal["train"] = "train"
    estimator: str = Field(
        description="Import path of a scikit-learn compatible class",
        examples=list(BY_ESTIMATOR),
        json_schema_extra=lambda schema: schema.update(options=estimator_options()),
    )
    params: dict[str, Any] = Field(default={}, description="Arguments for the estimator")

    def definition(self) -> dict[str, Any]:
        # These estimators came to the form later, with a preparation of their own. The others keep their fingerprints.
        algorithm = BY_ESTIMATOR.get(self.estimator)
        special = algorithm and (algorithm.scaled or not algorithm.graded)
        return {**super().definition(), **({"prepared": "scaled"} if special else {})}

    def learns(self) -> Task:
        return task_of(estimator_class(self.estimator)())

    @property
    def space(self) -> dict[str, Space]:
        """What the search tries: the space of the transform, or the usual one for the estimator."""
        algorithm = BY_ESTIMATOR.get(self.estimator)
        usual = self.space_usual(algorithm) if algorithm else {}
        free = {name: values for name, values in usual.items() if name not in self.params}
        return (self.tune.space if self.tune else {}) or space_parse(free)

    def settings_check(self, context: Context, schema: pl.Schema, features: list[str]) -> None:
        super().settings_check(context, schema, features)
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
        package = package_of(self.estimator)
        if package not in BOOSTERS:
            name = type(estimator).__name__
            if self.early_stopping:
                message = f"{name} does not stop early like that. LightGBM, XGBoost and CatBoost do"
                raise DefinitionError(message, field="early_stopping")
            for column, way in self.prepare.items():
                if way.encode == "native":
                    message = f"{name} takes no categories as they are. LightGBM, XGBoost and CatBoost do"
                    raise DefinitionError(message, field=f"prepare.{column}.encode")

    def member(self, params: dict[str, Any]) -> Member:
        algorithm = BY_ESTIMATOR.get(self.estimator)
        name = (algorithm and algorithm.name) or self.estimator.split(".")[-1]
        fixed = estimator_defaults(self.estimator, self.seed)
        return Member(name=name, estimator=self.estimator, params=params, fixed=fixed)

    def recipe(self, features: list[str], context: Context) -> Recipe:
        return self.recipe_of([self.member(context.resolve(self.params))], features)

    def compete(self, contest: Contest, recipe: Recipe, rows: pl.DataFrame) -> None:
        assert self.tune
        contest.enter(recipe, self.space, self.tune.trials, self.tune.seconds)
