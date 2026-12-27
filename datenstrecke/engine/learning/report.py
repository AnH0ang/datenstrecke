"""The curves and tables of a version or of an evaluation."""

from typing import Any

from pydantic import BaseModel

from datenstrecke.engine.learning.answers import Answers
from datenstrecke.engine.learning.contest import Entry, Trial
from datenstrecke.engine.learning.importance import importance_compute
from datenstrecke.engine.learning.metrics import ClassScore, classes_measure


class Report(BaseModel):
    """Curves and tables, small enough to live in the manifest of a snapshot."""

    curves: dict[str, list[list[float]]] = {}
    confusion: dict[str, Any] | None = None
    importance: list[tuple[str, float]] = []
    classes: list[ClassScore] = []
    folds: list[dict[str, float]] = []
    """Of a version: the metrics on each part of the rows that was held out."""
    leaderboard: list[Entry] = []
    """Of a version: what it was chosen from, the best first."""
    trials: list[Trial] = []
    """Of a version: what the search tried, in its order."""


def model_report(answers: Answers) -> Report:
    """The curves and tables of a model on labelled rows."""
    from sklearn import metrics

    model, truth, predicted, scores = answers.model, answers.truth, answers.predicted, answers.scores
    importance = importance_compute(model)
    if model.task == "regression":
        return Report(curves={"actual_predicted": curve(truth, predicted)}, importance=importance)
    labels = model.classes
    confusion = None
    if len(labels) <= 20:
        counts = metrics.confusion_matrix(truth, predicted, labels=labels).tolist()
        confusion = {"labels": [str(label) for label in labels], "counts": counts}
    curves = {}
    if scores is not None and len(labels) == 2 and len(set(truth)) == 2:
        curves = curves_compute(truth == labels[1], scores[:, 1])
    return Report(curves=curves, confusion=confusion, importance=importance, classes=classes_measure([answers]))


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
