from collections.abc import Mapping
from typing import Any, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.hashing import digest
from datenstrecke.engine.learning.algorithms import Task
from datenstrecke.engine.learning.columns import columns_of
from datenstrecke.engine.learning.contest import Contest
from datenstrecke.engine.learning.estimators import task_of
from datenstrecke.engine.learning.recipe import Member, Recipe
from datenstrecke.engine.steps.code import code_hash
from datenstrecke.engine.steps.context import RunContext
from datenstrecke.engine.steps.loading import step_load, trainer_of
from datenstrecke.engine.transforms.base_train import BaseTrain


class TrainPython(BaseTrain):
    """Fits a model with a Python function of the project, which gets the features and the labels."""

    type: Literal["train_python"] = "train_python"
    function: str = Field(pattern=r"^[A-Za-z_][\w.]*:[A-Za-z_]\w*$", description="Such as steps.models:fit_churn")
    params: dict[str, Any] = Field(default={}, description="Arguments for the function")
    task: Task = Field(
        default="classification", description="What the function fits. It decides the metrics and how rows are held out"
    )

    def code_hash(self, files: Mapping[str, str]) -> str:
        own, measuring = code_hash(files, self.function), super().code_hash(files)
        return digest(own + measuring) if measuring else own

    def learns(self) -> Task:
        return self.task

    def settings_check(self, context: Context, schema: pl.Schema, features: list[str]) -> None:
        for name in features:
            if columns_of([name], schema, {})[0].kind == "date":
                message = f"{name} is {schema[name]}, and a function gets only numbers and texts"
                raise DefinitionError(f"{message}. Take parts of it in a query node, or exclude it", field="features")
        label = schema[self.target]
        if label.is_float() if self.task == "classification" else not label.is_numeric():
            other = "regression" if self.task == "classification" else "classification"
            message = f"{self.target} is {label}. Set `task: {other}`, or change the type of the column"
            raise DefinitionError(message, field="task")
        if self.tune and not self.tune.space:
            raise DefinitionError("Say in `space` which arguments of the function to try", field="tune")
        trainer = trainer_of(step_load(context.root, self.function), self.function)
        trainer.params_check({*self.params, *(self.tune.space if self.tune else ())})

    def recipe(self, features: list[str], context: Context) -> Recipe:
        member = Member(name=self.function.split(":")[1], estimator=self.function, params=context.resolve(self.params))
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
            next(iter(trainer.inputs)): recipe.matrix(rows),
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
