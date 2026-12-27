"""What a model is measured by."""

import math
from typing import Any

import polars as pl

from datenstrecke.engine.learning.features import matrix
from datenstrecke.engine.learning.model import Model

METRICS = (
    "roc_auc", "average_precision", "f1", "precision", "recall", "accuracy", "log_loss", "rmse", "mae", "r2",
)  # fmt: skip
"""The usual metrics in the order in which people read them."""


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
