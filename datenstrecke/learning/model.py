"""A fitted model, and what is known about it before it is loaded."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any

import polars as pl
from pydantic import BaseModel

from datenstrecke.core.dtypes import type_parse
from datenstrecke.core.exceptions import StepError
from datenstrecke.learning.algorithms import Problem
from datenstrecke.learning.columns import Column, columns_of, matrix
from datenstrecke.learning.estimators import problem_of
from datenstrecke.learning.forecasting.timeline import Timeline
from datenstrecke.learning.interval import Interval
from datenstrecke.learning.recipe import Recipe
from datenstrecke.learning.unlabeled.names import clusters_name


class ModelSpec(BaseModel):
    """What scoring needs to know about a model before it is loaded."""

    target: str
    """Empty for one that learned without a target."""
    features: list[str]
    added: dict[str, str] = {}
    """The columns that a prediction adds, with their types. Empty as long as only a fitted model can tell."""
    timeline: Timeline | None = None
    """Of a model that says how series go on."""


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
    """Of a classifier, the names of the clusters, or for anomalies whether a row is one."""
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

    @property
    def learned_from(self) -> tuple[str, str]:
        """The dataset of the training data and the fingerprint of its snapshot. Both are empty when nobody knows."""
        dataset, _, fingerprint = self.trained_on.partition("@")
        return dataset, fingerprint


@dataclass
class Model:
    """A fitted estimator with what is needed to use it. Python steps may return one."""

    estimator: Any
    features: list[str]
    target: str = ""
    """Empty for a model that learns without a target."""
    metrics: dict[str, float] = field(default_factory=dict)
    params: dict[str, Any] = field(default_factory=dict)
    schema: dict[str, str] = field(default_factory=dict)
    interval: Interval | None = None
    recipe: Recipe | None = None
    manifest: ModelManifest | None = None
    sample: pl.DataFrame | None = None
    """A few of the rows it learned from. Predictions are explained by comparing a row with them."""
    names: list[str] = field(default_factory=list)
    """What the clusters of a clustering are called, in their order."""
    timeline: Timeline | None = None
    """Of a model that says how series go on: its columns, its steps and how far it looks ahead."""

    @property
    def task(self) -> Problem:
        return "forecasting" if self.timeline else problem_of(self.estimator)

    @property
    def final(self) -> Any:
        """The estimator behind the preparation."""
        return self.estimator[-1] if hasattr(self.estimator, "steps") else self.estimator

    @property
    def classes(self) -> list[Any]:
        """What a prediction can be. Empty for a regression."""
        if self.task == "anomalies":
            return [False, True]
        if self.task == "clustering":
            number = self.final.n_clusters if hasattr(self.final, "n_clusters") else self.final.n_components
            return self.names or clusters_name(number, {})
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
        if self.timeline:
            raise StepError("The model says how series go on, and nothing about single rows. Use a forecast transform")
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
        import numpy

        if threshold is None:
            if self.task == "anomalies":
                return self.outputs(frame)[:, 0] > self.limit
            found = self.estimator.predict(self.matrix(frame))
            return numpy.array(self.classes)[found] if self.task == "clustering" else found
        scores = self.scores(frame) if self.paired else None
        if scores is None:
            raise StepError("A threshold needs a model with two classes that gives probabilities")
        return numpy.array(self.classes)[(scores[:, 1] >= threshold).astype(int)]

    @property
    def limit(self) -> float:
        """The score from which on a row is an anomaly."""
        return -float(self.final.offset_)

    @property
    def paired(self) -> bool:
        """Whether there are two classes, of which one probability says it all."""
        return self.task == "classification" and len(self.classes) == 2

    @property
    def outcomes(self) -> list[str]:
        """The names of the columns of `outputs`."""
        if self.task in ("regression", "anomalies", "forecasting"):
            return [""]
        return [str(name) for name in (self.classes[1:] if self.paired else self.classes)]

    def outputs(self, frame: pl.DataFrame) -> Any:
        """What explanations explain: the predicted value, the probability of the second of two classes, or of each.

        For anomalies it is the score, from 0 to 1. A stranger row has a higher one.
        """
        import numpy

        if self.task == "regression":
            return numpy.asarray(self.labels(frame), dtype=float).reshape(-1, 1)
        if self.task == "anomalies":
            return -self.estimator.score_samples(self.matrix(frame)).reshape(-1, 1)
        scores = self.scores(frame)
        if scores is None:
            # A model without probabilities is sure of what it says.
            scores = (self.labels(frame)[:, None] == numpy.array(self.classes)[None, :]).astype(float)
        return scores[:, 1:] if self.paired else scores

    def added(self) -> dict[str, pl.DataType]:
        """Names and types of the columns that `predict` adds."""
        if self.task in ("regression", "forecasting"):
            ends = ["prediction_low", "prediction_high"] if self.interval else []
            return dict.fromkeys(["prediction", *ends], pl.Float64())
        if self.task == "anomalies":
            return {"prediction": pl.Boolean(), "score": pl.Float64()}
        if self.task == "clustering":
            graded = hasattr(self.estimator, "predict_proba")
            return {"prediction": pl.String(), **({"probability": pl.Float64()} if graded else {})}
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
        if self.task == "anomalies":
            columns += [self.outputs(frame)[:, 0]]
        if self.task == "clustering" and (scores := self.scores(frame)) is not None:
            columns += [scores.max(axis=1)]
        if self.task == "classification" and (scores := self.scores(frame)) is not None:
            columns += [scores[:, 1]] if len(self.classes) == 2 else list(scores.T)
        if self.interval:
            columns += self.interval.around(columns[0])
        # Some estimators answer in Float32.
        answers = zip(added.items(), columns, strict=True)
        return frame.with_columns(pl.Series(name, values).cast(dtype) for (name, dtype), values in answers)

    def forecast(
        self,
        rows: pl.DataFrame,
        future: pl.DataFrame | None = None,
        *,
        horizon: int | None = None,
        history: bool = False,
    ) -> pl.DataFrame:
        """The next steps of each series in `rows`, with `prediction` and its range.

        `future` holds what is known in advance about these steps. With `history`, the steps before them come along.
        """
        from datenstrecke.learning.forecasting.going_on import series_forecast

        return series_forecast(self, rows, future, horizon=horizon, history=history)

    def measure(self, frame: pl.DataFrame) -> dict[str, float]:
        """The usual metrics on rows with a label."""
        from datenstrecke.learning.answers import Answers
        from datenstrecke.learning.metrics import metrics_measure

        if not self.target:
            raise StepError("The model learned without a target, so nothing says whether it is right")
        return metrics_measure(Answers.of(self, frame.filter(pl.col(self.target).is_not_null())))
