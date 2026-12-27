"""A fitted model, and what is known about it before it is loaded."""

from dataclasses import dataclass, field
from typing import Any

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.errors import StepError
from datenstrecke.engine.learning.estimators import Task, task_of
from datenstrecke.engine.learning.features import matrix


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
    lock: str = ""
    """Hash of the lockfile that the model was trained with."""


@dataclass
class Model:
    """A fitted estimator with what is needed to use it. Python steps may return one."""

    estimator: Any
    features: list[str]
    target: str
    metrics: dict[str, float] = field(default_factory=dict)
    params: dict[str, Any] = field(default_factory=dict)
    schema: dict[str, str] = field(default_factory=dict)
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
            return {"prediction": pl.Float64()}
        names = ["probability"] if len(self.classes) == 2 else [f"probability_{name}" for name in self.classes]
        probabilities = names if hasattr(self.estimator, "predict_proba") else []
        return {"prediction": pl.Series(self.classes).dtype, **dict.fromkeys(probabilities, pl.Float64())}

    def predict(self, frame: pl.DataFrame) -> pl.DataFrame:
        """The frame with `prediction`, and for a classifier its probabilities."""
        missing = [name for name in self.features if name not in frame.columns]
        if missing:
            raise StepError(f"The model needs the columns {', '.join(missing)}")
        added = self.added()
        if frame.is_empty():
            return frame.with_columns(pl.lit(None, dtype=dtype).alias(name) for name, dtype in added.items())
        columns = [self.estimator.predict(matrix(frame, self.features))]
        if self.task == "classification" and (scores := self.scores(frame)) is not None:
            columns += [scores[:, 1]] if len(self.classes) == 2 else list(scores.T)
        return frame.with_columns(pl.Series(name, values) for name, values in zip(added, columns, strict=True))
