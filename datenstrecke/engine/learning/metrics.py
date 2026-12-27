"""What a model is measured by."""

import math
from typing import Any

import polars as pl

from datenstrecke.engine.learning.judged import Judged
from datenstrecke.engine.learning.model import Model

METRICS = (
    "roc_auc", "average_precision", "f1", "precision", "recall", "accuracy", "profit", "log_loss", "rmse", "mae", "r2",
)  # fmt: skip
"""The usual metrics in the order in which people read them."""

LOWER = frozenset({"log_loss", "rmse", "mae"})
"""The metrics of which less is better."""

SHARES = frozenset({"roc_auc", "average_precision", "f1", "precision", "recall", "accuracy", "r2"})
"""The metrics that end at 1, so that a difference between two of them means the same everywhere."""


def model_measure(model: Model, frame: pl.DataFrame, threshold: float | None = None) -> dict[str, float]:
    """The metrics of a model on labelled rows."""
    return metrics_compute(Judged.of(model, frame, threshold))


def metrics_compute(judged: Judged) -> dict[str, float]:
    from sklearn import metrics

    truth, predicted, scores, classes = judged.truth, judged.predicted, judged.scores, judged.classes
    if judged.task == "regression":
        found = {
            "rmse": metrics.root_mean_squared_error(truth, predicted),
            "mae": metrics.mean_absolute_error(truth, predicted),
            # One row has no spread to compare the errors with.
            "r2": metrics.r2_score(truth, predicted) if len(truth) > 1 else math.nan,
        }
    else:
        average: dict[str, Any] = {"average": "macro"}
        if judged.binary:
            average = {"average": "binary", "pos_label": classes[1]}
        found = {
            "accuracy": metrics.accuracy_score(truth, predicted),
            "precision": metrics.precision_score(truth, predicted, zero_division=0, **average),
            "recall": metrics.recall_score(truth, predicted, zero_division=0, **average),
            "f1": metrics.f1_score(truth, predicted, zero_division=0, **average),
        }
        if scores is not None and len(set(truth)) == len(classes):
            found["log_loss"] = metrics.log_loss(truth, scores, labels=classes)
            if judged.binary:
                found["roc_auc"] = metrics.roc_auc_score(judged.positive, scores[:, 1])
                found["average_precision"] = metrics.average_precision_score(judged.positive, scores[:, 1])
            else:
                found["roc_auc"] = metrics.roc_auc_score(truth, scores, multi_class="ovr", labels=classes)
    return {name: float(found[name]) for name in METRICS if name in found and math.isfinite(found[name])}


def metrics_average(found: list[dict[str, float]]) -> dict[str, float]:
    """The mean of each metric over the folds that all have it."""
    return {name: sum(metrics[name] for metrics in found) / len(found) for name in found[0]}


def metric_main(metrics: dict[str, float], wanted: str = "") -> str:
    """The metric that explanations and warnings talk about."""
    return wanted if wanted in metrics else next(iter(metrics))
