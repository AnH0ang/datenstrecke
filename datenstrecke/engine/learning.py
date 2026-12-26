"""Fitting, scoring and measuring scikit-learn compatible estimators on Polars frames."""

import importlib
import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

import polars as pl

from datenstrecke.engine.errors import DefinitionError, StepError, column_missing

if TYPE_CHECKING:
    from datenstrecke.engine.tracking import ModelManifest

type Task = Literal["classification", "regression"]

LOWER_IS_BETTER = {"log_loss", "rmse", "mae"}
MAIN_METRIC: dict[str, str] = {"classification": "roc_auc", "regression": "rmse"}
RARE = 0.01
CURVE_POINTS = 100


@dataclass
class Model:
    """A fitted estimator with what is needed to use it. Python steps may return one."""

    estimator: Any
    features: list[str]
    target: str
    metrics: dict[str, float] = field(default_factory=dict)
    params: dict[str, Any] = field(default_factory=dict)
    schema: dict[str, str] = field(default_factory=dict)
    manifest: "ModelManifest | None" = None

    @property
    def task(self) -> Task:
        return task_of(self.estimator)

    @property
    def classes(self) -> list[Any]:
        return [value.item() if hasattr(value, "item") else value for value in getattr(self.estimator, "classes_", [])]

    def predict(self, frame: pl.DataFrame) -> pl.DataFrame:
        """The frame with `prediction`, and for a classifier its probabilities."""
        missing = [name for name in self.features if name not in frame.columns]
        if missing:
            raise StepError(f"The model needs the columns {', '.join(missing)}")
        if frame.is_empty():
            return frame.with_columns(pl.lit(None, dtype=dtype).alias(name) for name, dtype in self.added().items())
        rows = matrix(frame, self.features)
        columns = {"prediction": pl.Series(self.estimator.predict(rows))}
        if self.task == "classification" and hasattr(self.estimator, "predict_proba"):
            scores = self.estimator.predict_proba(rows)
            if len(self.classes) == 2:
                columns["probability"] = pl.Series(scores[:, 1])
            else:
                columns |= {f"probability_{name}": pl.Series(scores[:, i]) for i, name in enumerate(self.classes)}
        return frame.with_columns(series.alias(name) for name, series in columns.items())

    def added(self) -> dict[str, pl.DataType]:
        """Names and types of the columns that `predict` adds."""
        if self.task == "regression":
            return {"prediction": pl.Float64()}
        added: dict[str, pl.DataType] = {"prediction": pl.Series(self.classes).dtype}
        if hasattr(self.estimator, "predict_proba"):
            binary = len(self.classes) == 2
            names = ["probability"] if binary else [f"probability_{name}" for name in self.classes]
            added |= {name: pl.Float64() for name in names}
        return added


def task_of(estimator: Any) -> Task:
    from sklearn.base import is_classifier, is_regressor

    if is_classifier(estimator):
        return "classification"
    if is_regressor(estimator):
        return "regression"
    raise DefinitionError("The estimator is neither a classifier nor a regressor", field="estimator")


def estimator_class(path: str) -> type:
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
    found = estimator_class(path)
    known = found().get_params()  # type: ignore[attr-defined]
    defaults = {"random_state": seed} if "random_state" in known else {}
    if "verbosity" in known or path.startswith("lightgbm."):
        defaults["verbosity"] = -1 if path.startswith("lightgbm.") else 0
    return found(**{**defaults, **params})


def treatment(name: str, dtype: pl.DataType) -> Literal["numeric", "text"]:
    if dtype.is_numeric() or dtype == pl.Boolean or dtype == pl.Null:
        return "numeric"
    if dtype in (pl.String, pl.Categorical, pl.Enum):
        return "text"
    raise DefinitionError(
        f"{name} is {dtype}. Turn it into a number or a category in a query node, or exclude it", field="features"
    )


def features_choose(schema: pl.Schema, target: str, features: list[str], exclude: list[str]) -> list[str]:
    """The feature columns, checked against the input schema."""
    for name, place in [(target, "target"), *((f, "features") for f in features), *((e, "exclude") for e in exclude)]:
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
    casts = {
        name: pl.Float64() if treatment(name, frame.schema[name]) == "numeric" else pl.String() for name in features
    }
    return frame.select(features).cast(casts)  # type: ignore[arg-type]


def pipeline_build(estimator: Any, frame: pl.DataFrame, features: list[str]) -> Any:
    """Preprocessing by column type, fitted with the estimator and stored inside the model."""
    from sklearn.compose import ColumnTransformer
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import OneHotEncoder

    numeric = [name for name in features if treatment(name, frame.schema[name]) == "numeric"]
    text = [name for name in features if name not in numeric]
    prepare = ColumnTransformer(
        [
            ("numeric", SimpleImputer(strategy="median", keep_empty_features=True), numeric),
            (
                "text",
                OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=RARE, sparse_output=False),
                text,
            ),
        ],
        verbose_feature_names_out=False,
    )
    return make_pipeline(prepare, estimator)


def model_fit(estimator: Any, frame: pl.DataFrame, target: str, features: list[str], params: dict[str, Any]) -> Model:
    from sklearn.base import clone

    fitted = pipeline_build(clone(estimator), frame, features).fit(
        matrix(frame, features), frame.get_column(target).to_numpy()
    )
    schema = {name: str(frame.schema[name]) for name in features}
    return Model(estimator=fitted, features=features, target=target, params=params, schema=schema)


def metrics_compute(task: Task, truth: Any, predicted: Any, scores: Any, classes: list[Any]) -> dict[str, float]:
    from sklearn import metrics

    if task == "regression":
        found = {
            "rmse": metrics.root_mean_squared_error(truth, predicted),
            "mae": metrics.mean_absolute_error(truth, predicted),
            "r2": metrics.r2_score(truth, predicted),
        }
    else:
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
                positive = [value == classes[1] for value in truth]
                found["roc_auc"] = metrics.roc_auc_score(positive, scores[:, 1])
                found["average_precision"] = metrics.average_precision_score(positive, scores[:, 1])
            else:
                found["roc_auc"] = metrics.roc_auc_score(truth, scores, multi_class="ovr", labels=classes)
    order = ["roc_auc", "average_precision", "f1", "precision", "recall", "accuracy", "log_loss", "rmse", "mae", "r2"]
    return {name: float(found[name]) for name in order if name in found and math.isfinite(found[name])}


def model_scores(model: Model, frame: pl.DataFrame) -> tuple[Any, Any, Any]:
    """Truth, predictions and class probabilities on labelled rows."""
    rows = matrix(frame, model.features)
    scores = model.estimator.predict_proba(rows) if hasattr(model.estimator, "predict_proba") else None
    return frame.get_column(model.target).to_numpy(), model.estimator.predict(rows), scores


def model_measure(model: Model, frame: pl.DataFrame) -> dict[str, float]:
    return metrics_compute(model.task, *model_scores(model, frame), model.classes)


def thinned(points: list[list[float]]) -> list[list[float]]:
    step = max(len(points) // CURVE_POINTS, 1)
    kept = points[::step]
    return kept if kept[-1] == points[-1] else [*kept, points[-1]]


def curves_compute(model: Model, frame: pl.DataFrame) -> dict[str, list[list[float]]]:
    from sklearn import metrics
    from sklearn.calibration import calibration_curve

    truth, predicted, scores = model_scores(model, frame)
    if model.task == "regression":
        pairs = [[float(a), float(b)] for a, b in zip(truth, predicted, strict=True)]
        return {"actual_predicted": thinned(pairs)}
    if scores is None or len(model.classes) != 2 or len(set(truth)) != 2:
        return {}
    positive = truth == model.classes[1]
    false_rate, true_rate, _ = metrics.roc_curve(positive, scores[:, 1])
    precision, recall, _ = metrics.precision_recall_curve(positive, scores[:, 1])
    observed, expected = calibration_curve(positive, scores[:, 1], n_bins=10, strategy="quantile")
    pairs = {
        "roc": zip(false_rate, true_rate, strict=True),
        "precision_recall": reversed(list(zip(recall, precision, strict=True))),
        "calibration": zip(expected, observed, strict=True),
    }
    return {name: thinned([[float(a), float(b)] for a, b in points]) for name, points in pairs.items()}


def confusion_compute(model: Model, frame: pl.DataFrame) -> dict[str, Any] | None:
    from sklearn import metrics

    if model.task != "classification" or len(model.classes) > 20:
        return None
    truth, predicted, _ = model_scores(model, frame)
    counts = metrics.confusion_matrix(truth, predicted, labels=model.classes)
    return {"labels": [str(name) for name in model.classes], "counts": counts.tolist()}


def importance_compute(model: Model) -> list[tuple[str, float]]:
    """How much each input column of the estimator weighs, as a share."""
    final = model.estimator[-1] if hasattr(model.estimator, "steps") else model.estimator
    weights = getattr(final, "feature_importances_", None)
    if weights is None and hasattr(final, "coef_"):
        weights = abs(final.coef_).reshape(-1, final.coef_.shape[-1]).mean(axis=0)
    if weights is None:
        return []
    named = hasattr(model.estimator, "steps")
    names = model.estimator[:-1].get_feature_names_out() if named else model.features
    total = float(sum(weights)) or 1.0
    pairs = [(str(name), float(weight) / total) for name, weight in zip(names, weights, strict=True)]
    return sorted(pairs, key=lambda pair: -pair[1])[:20]
