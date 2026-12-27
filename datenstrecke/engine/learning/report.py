"""The curves and tables of an evaluation."""

from typing import Any

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.learning.features import matrix
from datenstrecke.engine.learning.model import Model


class Report(BaseModel):
    """Evaluation curves and tables, small enough to live in the manifest of a snapshot."""

    curves: dict[str, list[list[float]]] = {}
    confusion: dict[str, Any] | None = None
    importance: list[tuple[str, float]] = []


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
    names = model.features
    if pipeline and len(model.estimator) > 1:
        try:
            names = model.estimator[:-1].get_feature_names_out()
        except AttributeError:
            # A step such as a FunctionTransformer does not say what it makes of the columns.
            return []
    total = float(sum(weights)) or 1.0
    pairs = [(str(name), float(weight) / total) for name, weight in zip(names, weights, strict=True)]
    return sorted(pairs, key=lambda pair: -pair[1])[:20]
