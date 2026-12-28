"""What a model is measured by."""

import math
from typing import Any

from pydantic import BaseModel

from datenstrecke.engine.learning.answers import Answers
from datenstrecke.engine.learning.forecasting.measuring import forecast_measure
from datenstrecke.engine.learning.interval import ENDS

METRICS = (
    "roc_auc", "average_precision", "f1", "precision", "recall", "accuracy", "balanced_accuracy", "mcc", "profit",
    "log_loss", "brier", "mase", "wape", "smape", "rmse", "mae", "mape", "r2", "interval_coverage", "interval_width",
)  # fmt: skip
"""The usual metrics in the order in which people read them."""

MINIMIZED = frozenset({
    "log_loss", "brier", "mase", "wape", "smape", "rmse", "mae", "mape", "interval_width",
})  # fmt: skip
"""The metrics of which less is better."""

SHARES = frozenset({
    "roc_auc", "average_precision", "f1", "precision", "recall", "accuracy", "balanced_accuracy", "mcc", "r2",
})  # fmt: skip
"""The metrics that end at 1, so that a difference between two of them means the same everywhere."""

AHEAD = frozenset({"mase", "wape", "smape"})
"""The metrics that only a forecast has."""

FORECAST = ("mase", "wape", "smape", "rmse", "mae", "mape")
"""The metrics that a forecast can be chosen by. The first one is the usual one."""

LATER = frozenset({"profit", "interval_coverage", "interval_width"})
"""The metrics that only an evaluation has, so that no version can be chosen by them."""


def metrics_sort(metrics: dict[str, float], main: str = "") -> dict[str, float]:
    """The main metric first, then the usual ones. A JSON column does not keep an order."""
    names = dict.fromkeys([main, *METRICS, *sorted(metrics)])
    return {name: metrics[name] for name in names if name in metrics}


def metric_main(metrics: dict[str, float], wanted: str = "") -> str:
    """The metric that explanations and warnings talk about."""
    return wanted if wanted in metrics else next(iter(metrics))


class ClassScore(BaseModel):
    """How well one class is found."""

    label: str
    precision: float
    recall: float
    f1: float
    rows: int


def metrics_measure(answers: Answers) -> dict[str, float]:
    """The usual metrics for the task of the model."""
    from sklearn import metrics

    model, truth, predicted, scores = answers.model, answers.truth, answers.predicted, answers.scores
    if model.timeline:
        found = forecast_measure(answers.rows, model.target, model.timeline.series)
    elif model.task == "regression":
        found = {
            "rmse": metrics.root_mean_squared_error(truth, predicted),
            "mae": metrics.mean_absolute_error(truth, predicted),
            # One row has no spread to compare the errors with.
            "r2": metrics.r2_score(truth, predicted) if len(truth) > 1 else math.nan,
        }
        # An error in percent of nothing is no number.
        if (truth != 0).all():
            found["mape"] = metrics.mean_absolute_percentage_error(truth, predicted)
        if model.interval and all(name in answers.rows.columns for name in ENDS):
            ranges = answers.rows.select(model.target, *ENDS).drop_nulls()
            low, high = (ranges[name].to_numpy() for name in ENDS)
            if len(ranges):
                within = ranges[model.target].to_numpy()
                found["interval_coverage"] = ((low <= within) & (within <= high)).mean()
                found["interval_width"] = (high - low).mean()
    else:
        classes = model.classes
        average: dict[str, Any] = {"average": "macro"}
        if answers.binary:
            average = {"average": "binary", "pos_label": classes[1]}
        found = {
            "accuracy": metrics.accuracy_score(truth, predicted),
            "balanced_accuracy": metrics.balanced_accuracy_score(truth, predicted),
            "mcc": metrics.matthews_corrcoef(truth, predicted),
            "precision": metrics.precision_score(truth, predicted, zero_division=0, **average),
            "recall": metrics.recall_score(truth, predicted, zero_division=0, **average),
            "f1": metrics.f1_score(truth, predicted, zero_division=0, **average),
        }
        if scores is not None and len(set(truth)) == len(classes):
            found["log_loss"] = metrics.log_loss(truth, scores, labels=classes)
            if answers.binary:
                found["roc_auc"] = metrics.roc_auc_score(answers.positive, scores[:, 1])
                found["average_precision"] = metrics.average_precision_score(answers.positive, scores[:, 1])
                found["brier"] = metrics.brier_score_loss(answers.positive, scores[:, 1])
            else:
                found["roc_auc"] = metrics.roc_auc_score(truth, scores, multi_class="ovr", labels=classes)
    return {name: float(found[name]) for name in METRICS if name in found and math.isfinite(found[name])}


def classes_measure(answers: list[Answers]) -> list[ClassScore]:
    """The scores of each class of a classifier, over every row that was measured."""
    import numpy as np
    from sklearn.metrics import precision_recall_fscore_support

    labels = answers[0].model.classes
    if len(labels) not in range(1, 51):
        return []
    truth, predicted = (np.concatenate([getattr(one, name) for one in answers]) for name in ("truth", "predicted"))
    found: Any = precision_recall_fscore_support(truth, predicted, labels=labels, average=None, zero_division=0)
    return [
        ClassScore(label=str(label), precision=precision, recall=recall, f1=f1, rows=rows)
        for label, (precision, recall, f1, rows) in zip(labels, zip(*found, strict=True), strict=True)
    ]
