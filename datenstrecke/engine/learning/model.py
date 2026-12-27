"""A fitted model, and what is known about it before it is loaded."""

from dataclasses import dataclass, field
from typing import Any

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.errors import StepError
from datenstrecke.engine.learning.algorithms import Task
from datenstrecke.engine.learning.estimators import task_of
from datenstrecke.engine.learning.features import matrix
from datenstrecke.engine.learning.interval import Interval
from datenstrecke.engine.learning.recipe import Recipe


class ModelSpec(BaseModel):
    """What scoring needs to know about a model before it is loaded."""

    target: str
    features: list[str]
    added: dict[str, str] = {}
    """The columns that a prediction adds, with their types. Empty as long as only a fitted model can tell."""


class ModelManifest(ModelSpec):
    """What a snapshot of a model records. The model itself lives in MLflow."""

    uri: str
    version: str
    run_id: str
    task: str
    classes: list[Any] = []
    schema_: dict[str, str] = {}
    params: dict[str, Any] = {}
    trained_on: str = ""
    """Dataset and fingerprint of the training data, as `dataset@fingerprint`."""
    metric: str = ""
    """The metric that versions are compared by."""
    minimize: bool = False
    """Whether less of a metric of the project is better. The usual metrics are known."""
    lock: str = ""
    """Hash of the lockfile that the model was trained with."""
    interval: Interval | None = None
    recipe: Recipe | None = None
    """How it was fitted. None for a model that a python step returned."""


@dataclass
class Model:
    """A fitted estimator with what is needed to use it. Python steps may return one."""

    estimator: Any
    features: list[str]
    target: str
    metrics: dict[str, float] = field(default_factory=dict)
    params: dict[str, Any] = field(default_factory=dict)
    schema: dict[str, str] = field(default_factory=dict)
    interval: Interval | None = None
    recipe: Recipe | None = None
    manifest: ModelManifest | None = None

    @property
    def task(self) -> Task:
        return task_of(self.estimator)

    @property
    def classes(self) -> list[Any]:
        return [value.item() if hasattr(value, "item") else value for value in getattr(self.estimator, "classes_", [])]

    def scores(self, frame: pl.DataFrame) -> Any | None:
        """The probability of every class, where the estimator gives them."""
        if not hasattr(self.estimator, "predict_proba"):
            return None
        return self.estimator.predict_proba(matrix(frame, self.features))

    def added(self) -> dict[str, pl.DataType]:
        """Names and types of the columns that `predict` adds."""
        if self.task == "regression":
            ends = ["prediction_low", "prediction_high"] if self.interval else []
            return dict.fromkeys(["prediction", *ends], pl.Float64())
        names = ["probability"] if len(self.classes) == 2 else [f"probability_{name}" for name in self.classes]
        probabilities = names if hasattr(self.estimator, "predict_proba") else []
        return {"prediction": pl.Series(self.classes).dtype, **dict.fromkeys(probabilities, pl.Float64())}

    def predict(self, frame: pl.DataFrame) -> pl.DataFrame:
        """The frame with `prediction`, and with the probabilities or the interval that belong to it."""
        missing = [name for name in self.features if name not in frame.columns]
        if missing:
            raise StepError(f"The model needs the columns {', '.join(missing)}")
        added = self.added()
        if frame.is_empty():
            return frame.with_columns(pl.lit(None, dtype=dtype).alias(name) for name, dtype in added.items())
        columns = [self.estimator.predict(matrix(frame, self.features))]
        if self.task == "classification" and (scores := self.scores(frame)) is not None:
            columns += [scores[:, 1]] if len(self.classes) == 2 else list(scores.T)
        if self.interval:
            columns += self.interval.around(columns[0])
        # Some estimators answer in Float32.
        answers = zip(added.items(), columns, strict=True)
        return frame.with_columns(pl.Series(name, values).cast(dtype) for (name, dtype), values in answers)

    def measure(self, frame: pl.DataFrame) -> dict[str, float]:
        """The usual metrics on rows with a label."""
        from datenstrecke.engine.learning.answers import Answers
        from datenstrecke.engine.learning.metrics import metrics_measure

        return metrics_measure(Answers.of(self, frame.filter(pl.col(self.target).is_not_null())))
