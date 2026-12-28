"""A fitted model, and what is known about it before it is loaded."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.dtypes import type_parse
from datenstrecke.engine.errors import StepError
from datenstrecke.engine.learning.algorithms import Task
from datenstrecke.engine.learning.columns import Column, columns_of, matrix
from datenstrecke.engine.learning.estimators import task_of
from datenstrecke.engine.learning.interval import Interval
from datenstrecke.engine.learning.recipe import Recipe


class ModelSpec(BaseModel):
    """What scoring needs to know about a model before it is loaded."""

    target: str
    features: list[str]
    added: dict[str, str] = {}
    """The columns that a prediction adds, with their types. Empty as long as only a fitted model can tell."""


class ModelInput(BaseModel):
    """What a form needs to know about a feature."""

    name: str
    type: str
    typical: Any = None
    """The median, or the most frequent value."""
    min: float | None = None
    max: float | None = None
    choices: list[str] = []
    """The most frequent values of a text."""


class ModelManifest(ModelSpec):
    """What a snapshot of a model records. The model itself lives in MLflow."""

    uri: str
    version: str
    run_id: str
    task: str
    classes: list[Any] = []
    schema_: dict[str, str] = {}
    inputs: list[ModelInput] = []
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
    sample: pl.DataFrame | None = None
    """A few of the rows it learned from. Predictions are explained by comparing a row with them."""

    @property
    def task(self) -> Task:
        return task_of(self.estimator)

    @property
    def classes(self) -> list[Any]:
        return [value.item() if hasattr(value, "item") else value for value in getattr(self.estimator, "classes_", [])]

    @cached_property
    def types(self) -> dict[str, pl.DataType]:
        """The types of the features when the model learned from them. Empty when nobody wrote them down."""
        return {name: type_parse(text) for name, text in self.schema.items()}

    def columns(self, schema: Mapping[str, pl.DataType]) -> list[Column]:
        """The features with how each is prepared. `schema` belongs to the rows that the model is used on."""
        return columns_of(self.features, {**schema, **self.types}, self.recipe.prepare if self.recipe else {})

    def matrix(self, frame: pl.DataFrame) -> pl.DataFrame:
        """The features of some rows, in the types that the estimator takes."""
        # A column without any value does not say what it is, but the model knows it.
        empty: Any = {name: dtype for name, dtype in self.types.items() if frame.schema.get(name) == pl.Null}
        return matrix(frame.cast(empty), self.features)

    def scores(self, frame: pl.DataFrame) -> Any | None:
        """The probability of every class, where the estimator gives them."""
        if not hasattr(self.estimator, "predict_proba"):
            return None
        return self.estimator.predict_proba(self.matrix(frame))

    def labels(self, frame: pl.DataFrame, threshold: float | None = None) -> Any:
        """The predicted class or value of every row.

        With a threshold, the second of two classes is predicted from this probability on.
        """
        if threshold is None:
            return self.estimator.predict(self.matrix(frame))
        import numpy

        scores = self.scores(frame) if len(self.classes) == 2 else None
        if scores is None:
            raise StepError("A threshold needs a model with two classes that gives probabilities")
        return numpy.array(self.classes)[(scores[:, 1] >= threshold).astype(int)]

    @property
    def outcomes(self) -> list[str]:
        """The names of the columns of `outputs`."""
        if self.task == "regression":
            return [""]
        return [str(name) for name in (self.classes[1:] if len(self.classes) == 2 else self.classes)]

    def outputs(self, frame: pl.DataFrame) -> Any:
        """What explanations explain: the predicted value, the probability of the second of two classes, or of each."""
        import numpy

        if self.task == "regression":
            return numpy.asarray(self.labels(frame), dtype=float).reshape(-1, 1)
        scores = self.scores(frame)
        if scores is None:
            # A model without probabilities is sure of what it says.
            scores = (self.labels(frame)[:, None] == numpy.array(self.classes)[None, :]).astype(float)
        return scores[:, 1:] if len(self.classes) == 2 else scores

    def added(self) -> dict[str, pl.DataType]:
        """Names and types of the columns that `predict` adds."""
        if self.task == "regression":
            ends = ["prediction_low", "prediction_high"] if self.interval else []
            return dict.fromkeys(["prediction", *ends], pl.Float64())
        names = ["probability"] if len(self.classes) == 2 else [f"probability_{name}" for name in self.classes]
        probabilities = names if hasattr(self.estimator, "predict_proba") else []
        return {"prediction": pl.Series(self.classes).dtype, **dict.fromkeys(probabilities, pl.Float64())}

    def predict(self, frame: pl.DataFrame, threshold: float | None = None) -> pl.DataFrame:
        """The frame with `prediction`, and with the probabilities or the interval that belong to it."""
        missing = [name for name in self.features if name not in frame.columns]
        if missing:
            raise StepError(f"The model needs the columns {', '.join(missing)}")
        added = self.added()
        if frame.is_empty():
            return frame.with_columns(pl.lit(None, dtype=dtype).alias(name) for name, dtype in added.items())
        columns = [self.labels(frame, threshold)]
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
