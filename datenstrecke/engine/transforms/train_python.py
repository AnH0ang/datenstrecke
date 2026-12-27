from collections.abc import Mapping
from typing import Any, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.learning.estimators import Task
from datenstrecke.engine.learning.features import matrix
from datenstrecke.engine.learning.model import Model
from datenstrecke.engine.steps.code import code_hash
from datenstrecke.engine.steps.context import RunContext
from datenstrecke.engine.steps.loading import step_load, trainer_of
from datenstrecke.engine.transforms.base_train import BaseTrain


class TrainPython(BaseTrain):
    """Fits a model with a Python function of the project, which gets the features and the labels."""

    type: Literal["train_python"] = "train_python"
    function: str = Field(pattern=r"^[A-Za-z_][\w.]*:[A-Za-z_]\w*$", description="Such as steps.models:fit_churn")
    task: Task = Field(
        default="classification", description="What the function fits. It decides the metrics and how rows are held out"
    )

    def code_hash(self, files: Mapping[str, str]) -> str:
        return code_hash(files, self.function)

    def learns(self) -> Task:
        return self.task

    def settings_check(self, context: Context, label: pl.DataType) -> None:
        if label.is_float() if self.task == "classification" else not label.is_numeric():
            other = "regression" if self.task == "classification" else "classification"
            message = f"{self.target} is {label}. Set `task: {other}`, or change the type of the column"
            raise DefinitionError(message, field="task")
        trainer = trainer_of(step_load(context.root, self.function), self.function)
        trainer.params_check({*self.params, *(self.tune.space if self.tune else ())})

    def fit(self, rows: pl.DataFrame, features: list[str], params: dict[str, Any], context: Context) -> Model:
        function = step_load(context.root, self.function)
        trainer = trainer_of(function, self.function)
        # The columns come in the types in which they come for a prediction, so the model meets nothing new later.
        arguments: dict[Any, Any] = {
            next(iter(trainer.inputs)): matrix(rows, features),
            trainer.labels: rows.get_column(self.target),
        }
        if trainer.context:
            arguments[trainer.context] = RunContext.of(context)
        estimator = function(**arguments, **params)
        if not hasattr(estimator, "predict"):
            raise StepError(f"{self.function} must return a fitted estimator, not {type(estimator).__name__}")
        schema = {name: str(rows.schema[name]) for name in features}
        model = Model(estimator=estimator, features=features, target=self.target, params=params, schema=schema)
        if model.task != self.task:
            raise StepError(f"{self.function} fits a model for {model.task}. Set `task: {model.task}`")
        return model
