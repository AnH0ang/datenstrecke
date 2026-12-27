"""Fitting, scoring and measuring scikit-learn compatible estimators on Polars frames."""

import importlib
import math
from dataclasses import dataclass, field
from typing import Any, Literal

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.errors import DefinitionError, StepError, column_missing

type Task = Literal["classification", "regression"]

METRICS = (
    "roc_auc", "average_precision", "f1", "precision", "recall", "accuracy", "log_loss", "rmse", "mae", "r2",
)  # fmt: skip
"""The usual metrics in the order in which people read them."""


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


class Report(BaseModel):
    """Evaluation curves and tables, small enough to live in the manifest of a snapshot."""

    curves: dict[str, list[list[float]]] = {}
    confusion: dict[str, Any] | None = None
    importance: list[tuple[str, float]] = []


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


# ------------------------------------------------------------------ estimators


def task_of(estimator: Any) -> Task:
    from sklearn.base import is_classifier, is_regressor

    if is_classifier(estimator):
        return "classification"
    if is_regressor(estimator):
        return "regression"
    raise DefinitionError("The estimator is neither a classifier nor a regressor", field="estimator")


def estimator_class(path: str) -> Any:
    from sklearn.base import BaseEstimator

    module, _, name = path.rpartition(".")
    try:
        found = getattr(importlib.import_module(module), name)
    except (ImportError, AttributeError, ValueError) as error:
        raise DefinitionError(f"Cannot import the estimator {path}", field="estimator") from error
    if not (isinstance(found, type) and issubclass(found, BaseEstimator)):
        raise DefinitionError(f"{path} is not a scikit-learn estimator", field="estimator")
    return found


def estimator_build(path: str, params: dict[str, Any], seed: int) -> Any:
    """The estimator with a fixed seed and without its progress messages."""
    found = estimator_class(path)
    known = found().get_params()
    defaults = {"random_state": seed} if "random_state" in known else {}
    if path.startswith("lightgbm."):
        defaults["verbosity"] = -1
    elif "verbosity" in known:
        defaults["verbosity"] = 0
    return found(**{**defaults, **params})


# ------------------------------------------------------------------ features


def treatment(name: str, dtype: pl.DataType) -> Literal["numeric", "text"]:
    if dtype.is_numeric() or dtype in (pl.Boolean, pl.Null):
        return "numeric"
    if dtype in (pl.String, pl.Categorical, pl.Enum):
        return "text"
    message = f"{name} is {dtype}. Turn it into a number or a category in a query node, or exclude it"
    raise DefinitionError(message, field="features")


def features_choose(schema: pl.Schema, target: str, features: list[str], exclude: list[str]) -> list[str]:
    """The feature columns, checked against the input schema."""
    for place, names in {"target": [target], "features": features, "exclude": exclude}.items():
        for name in names:
            if name not in schema:
                raise DefinitionError(column_missing(name, schema.names()), field=place)
    chosen = features or [name for name in schema.names() if name != target and name not in exclude]
    if target in chosen:
        raise DefinitionError(f"The target {target} cannot be a feature", field="features")
    for name in chosen:
        treatment(name, schema[name])
    return chosen


def matrix(frame: pl.DataFrame, features: list[str]) -> pl.DataFrame:
    """The feature columns in the few types that scikit-learn takes."""
    numeric = [name for name in features if treatment(name, frame.schema[name]) == "numeric"]
    text = [name for name in features if name not in numeric]
    return frame.select(features).with_columns(pl.col(numeric).cast(pl.Float64), pl.col(text).cast(pl.String))


# ------------------------------------------------------------------ fitting and measuring


def model_fit(estimator: Any, frame: pl.DataFrame, target: str, features: list[str], params: dict[str, Any]) -> Model:
    """A copy of the estimator, fitted together with the preparation that each column type needs."""
    from sklearn.base import clone
    from sklearn.compose import ColumnTransformer
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import OneHotEncoder

    numeric = [name for name in features if treatment(name, frame.schema[name]) == "numeric"]
    text = [name for name in features if name not in numeric]
    encoder = OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=0.01, sparse_output=False)
    prepare = ColumnTransformer(
        [("numeric", SimpleImputer(strategy="median", keep_empty_features=True), numeric), ("text", encoder, text)],
        verbose_feature_names_out=False,
    )
    fitted = make_pipeline(prepare, clone(estimator)).fit(matrix(frame, features), frame.get_column(target).to_numpy())
    schema = {name: str(frame.schema[name]) for name in features}
    return Model(estimator=fitted, features=features, target=target, params=params, schema=schema)


def model_measure(model: Model, frame: pl.DataFrame) -> dict[str, float]:
    """The metrics of a model on labelled rows."""
    from sklearn import metrics

    truth = frame.get_column(model.target).to_numpy()
    predicted = model.estimator.predict(matrix(frame, model.features))
    if model.task == "regression":
        found = {
            "rmse": metrics.root_mean_squared_error(truth, predicted),
            "mae": metrics.mean_absolute_error(truth, predicted),
            "r2": metrics.r2_score(truth, predicted),
        }
    else:
        classes, scores = model.classes, model.scores(frame)
        binary = len(classes) == 2
        average: dict[str, Any] = {"average": "binary", "pos_label": classes[1]} if binary else {"average": "macro"}
        found = {
            "accuracy": metrics.accuracy_score(truth, predicted),
            "precision": metrics.precision_score(truth, predicted, zero_division=0, **average),
            "recall": metrics.recall_score(truth, predicted, zero_division=0, **average),
            "f1": metrics.f1_score(truth, predicted, zero_division=0, **average),
        }
        if scores is not None and len(set(truth)) == len(classes):
            found["log_loss"] = metrics.log_loss(truth, scores, labels=classes)
            if binary:
                positive = truth == classes[1]
                found["roc_auc"] = metrics.roc_auc_score(positive, scores[:, 1])
                found["average_precision"] = metrics.average_precision_score(positive, scores[:, 1])
            else:
                found["roc_auc"] = metrics.roc_auc_score(truth, scores, multi_class="ovr", labels=classes)
    return {name: float(found[name]) for name in METRICS if name in found and math.isfinite(found[name])}


def model_report(model: Model, frame: pl.DataFrame) -> Report:
    """The curves and tables of a model on labelled rows."""
    from sklearn import metrics

    truth = frame.get_column(model.target).to_numpy()
    predicted = model.estimator.predict(matrix(frame, model.features))
    importance = importance_compute(model)
    if model.task == "regression":
        return Report(curves={"actual_predicted": curve(truth, predicted)}, importance=importance)
    labels = model.classes
    confusion = None
    if len(labels) <= 20:
        counts = metrics.confusion_matrix(truth, predicted, labels=labels).tolist()
        confusion = {"labels": [str(label) for label in labels], "counts": counts}
    scores = model.scores(frame)
    curves = {}
    if scores is not None and len(labels) == 2 and len(set(truth)) == 2:
        curves = curves_compute(truth == labels[1], scores[:, 1])
    return Report(curves=curves, confusion=confusion, importance=importance)


def curves_compute(positive: Any, scores: Any) -> dict[str, list[list[float]]]:
    from sklearn import metrics
    from sklearn.calibration import calibration_curve

    false_rate, true_rate, _ = metrics.roc_curve(positive, scores)
    precision, recall, _ = metrics.precision_recall_curve(positive, scores)
    observed, expected = calibration_curve(positive, scores, n_bins=10, strategy="quantile")
    return {
        "roc": curve(false_rate, true_rate),
        "precision_recall": curve(recall[::-1], precision[::-1]),
        "calibration": curve(expected, observed),
    }


def curve(across: Any, up: Any) -> list[list[float]]:
    """About a hundred points of a curve, with its last one."""
    points = [[float(x), float(y)] for x, y in zip(across, up, strict=True)]
    kept = points[:: max(len(points) // 100, 1)]
    return kept if kept[-1] == points[-1] else [*kept, points[-1]]


def importance_compute(model: Model) -> list[tuple[str, float]]:
    """How much each input column of the estimator weighs, as a share."""
    pipeline = hasattr(model.estimator, "steps")
    final = model.estimator[-1] if pipeline else model.estimator
    weights = getattr(final, "feature_importances_", None)
    if weights is None and hasattr(final, "coef_"):
        weights = abs(final.coef_).reshape(-1, final.coef_.shape[-1]).mean(axis=0)
    if weights is None:
        return []
    names = model.estimator[:-1].get_feature_names_out() if pipeline else model.features
    total = float(sum(weights)) or 1.0
    pairs = [(str(name), float(weight) / total) for name, weight in zip(names, weights, strict=True)]
    return sorted(pairs, key=lambda pair: -pair[1])[:20]
