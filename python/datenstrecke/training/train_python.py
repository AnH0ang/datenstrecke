from typing import Any, Literal

import polars as pl

from datenstrecke.context import Context
from datenstrecke.errors import StepError
from datenstrecke.learning.algorithms import Task
from datenstrecke.learning.contest import Contest
from datenstrecke.learning.estimators import task_of
from datenstrecke.learning.features import matrix
from datenstrecke.learning.recipe import Member, Recipe
from datenstrecke.steps.context import RunContext
from datenstrecke.steps.loading import step_load, trainer_of
from datenstrecke.training.base_train import BaseTrain


class TrainPython(BaseTrain):
    """Fits a model with a Python function of the project, which gets the features and the labels."""

    type: Literal["train_python"] = "train_python"
    function: str
    params: dict[str, Any] = {}
    task: Task = "classification"

    def learns(self) -> Task:
        return self.task

    def settings_check(self, context: Context) -> None:
        trainer = trainer_of(step_load(context.root, self.function), self.function)
        trainer.params_check({*self.params, *(self.tune.space if self.tune else ())})

    def recipe(self, features: list[str], context: Context) -> Recipe:
        member = Member(name=self.function.split(":")[1], estimator=self.function, params=self.params)
        return Recipe(
            target=self.target, features=features, members=[member], calibrate=self.calibrate, validation=self.rule,
            seed=self.seed,
        )  # fmt: skip

    def compete(self, contest: Contest, recipe: Recipe, rows: pl.DataFrame) -> None:
        assert self.tune
        contest.enter(recipe, self.tune.space, self.tune.trials, self.tune.seconds)

    def estimator_fit(self, recipe: Recipe, context: Context, rows: pl.DataFrame) -> Any:
        function = step_load(context.root, self.function)
        trainer = trainer_of(function, self.function)
        # The columns come in the types in which they come for a prediction, so the model meets nothing new later.
        arguments: dict[Any, Any] = {
            next(iter(trainer.inputs)): matrix(rows, recipe.features),
            trainer.labels: rows.get_column(self.target),
        }
        if trainer.context:
            arguments[trainer.context] = RunContext.of(context)
        estimator = function(**arguments, **recipe.params)
        if not hasattr(estimator, "predict"):
            raise StepError(f"{self.function} must return a fitted estimator, not {type(estimator).__name__}")
        fitted = task_of(estimator)
        if fitted != self.task:
            raise StepError(f"{self.function} fits a model for {fitted}. Set `task: {fitted}`")
        return estimator
