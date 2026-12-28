"""Everything that an evaluation or a training records besides the metrics."""

from dataclasses import dataclass, field, replace
from typing import Any

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.learning.answers import Answers
from datenstrecke.engine.learning.contest import Entry, Trial
from datenstrecke.engine.learning.curves import Curves, curves_classes, curves_regression
from datenstrecke.engine.learning.effects import Dependence, Effect, dependence_compute, effects_compute
from datenstrecke.engine.learning.fairness import Comparison, Fairness, fairness_compare
from datenstrecke.engine.learning.forecasting.panel import panel_build
from datenstrecke.engine.learning.forecasting.report import Forecasting, forecasting_describe
from datenstrecke.engine.learning.groups import Grouping, groups_measure
from datenstrecke.engine.learning.importance import Loss, importance_compute, importance_permuted
from datenstrecke.engine.learning.inputs import sample_take
from datenstrecke.engine.learning.judge import Judge
from datenstrecke.engine.learning.metrics import ClassScore, classes_measure, metric_main
from datenstrecke.engine.learning.mistakes import mistakes_find
from datenstrecke.engine.learning.model import Model
from datenstrecke.engine.learning.profit import Profit
from datenstrecke.engine.learning.thresholds import thresholds_count
from datenstrecke.engine.learning.trees import Tree
from datenstrecke.engine.learning.unlabeled.anomalies import Anomalies
from datenstrecke.engine.learning.unlabeled.clustering import Clustering
from datenstrecke.engine.learning.warnings import Finding, Subject, warnings_find

EXPLAINED = 10
"""How many features get a partial dependence plot, the most important first."""


class Stage(BaseModel):
    """One point of a learning curve."""

    rows: int
    learned: dict[str, float]
    """The metrics on the rows that the model learned from."""
    measured: dict[str, float]
    """The metrics on rows that it did not see."""


class Report(BaseModel):
    """Small enough to live in the manifest of a snapshot. The Studio draws it."""

    rows: int = 0
    metric: str = ""
    """The main metric, which the losses are measured in."""
    minimized: list[str] = []
    """The metrics of which less is better, with those of the project."""
    recorded: bool = False
    """The predictions were already in the rows, so the model of the evaluation need not have made them."""
    outcomes: list[str] = []
    """What is explained: the second of two classes, each of several, or one empty name for a number."""
    curves: Curves = {}
    """Of a regression, or of the second of two classes."""
    class_curves: dict[str, Curves] = {}
    """With more than two classes: the curves of each against all others."""
    classes: list[ClassScore] = []
    confusion: dict[str, Any] | None = None
    threshold: float | None = None
    thresholds: list[list[float]] = []
    """Threshold, true positives, false positives, false negatives and true negatives."""
    profit: Profit | None = None
    importance: list[tuple[str, float]] = []
    """What the estimator says itself, by prepared column."""
    losses: list[Loss] = []
    effects: list[Effect] = []
    dependence: list[Dependence] = []
    groups: list[Grouping] = []
    fairness: list[Comparison] = []
    mistakes: Tree | None = None
    folds: list[dict[str, float]] = []
    """Of a version: the metrics on each part of the rows that was held out."""
    leaderboard: list[Entry] = []
    """Of a version: what it was chosen from, the best first."""
    trials: list[Trial] = []
    """Of a version: what the search tried, in its order."""
    learning: list[Stage] = []
    trees: int = 0
    """How many trees the model has, so that nobody is offered to look at none."""
    warnings: list[Finding] = []
    clusters: Clustering | None = None
    """Of a version of a clustering."""
    anomalies: Anomalies | None = None
    """Of a version that finds anomalies."""
    forecast: Forecasting | None = None
    """Of a version that says how series go on, and of what measures one."""


@dataclass(frozen=True)
class Questions:
    """What an evaluation is asked besides the usual curves."""

    threshold: float | None = None
    profit: Profit | None = None
    groups: list[str] = field(default_factory=list)
    fairness: Fairness | None = None
    explain: bool = True


def model_report(
    answers: Answers, frame: pl.DataFrame, judge: Judge, metrics: dict[str, float], questions: Questions
) -> Report:
    """The curves and tables of a model on labelled rows. `frame` has them without what the model says."""
    model = answers.model
    if model.timeline:
        return forecast_report(answers, frame, judge, metrics, questions)
    metric = metric_main(metrics, model.manifest.metric if model.manifest else "")
    report = Report(
        rows=frame.height,
        metric=metric,
        minimized=[name for name in metrics if name in judge.minimized],
        outcomes=model.outcomes,
        importance=importance_compute(model),
        classes=classes_measure([answers]),
        groups=groups_measure(answers, frame, questions.groups),
        recorded=answers.recorded,
    )
    # Whoever keeps predictions for later may keep them without the features.
    known = all(name in frame.columns for name in model.features)
    if known:
        report.mistakes = mistakes_find(answers, frame)
    if model.task == "regression":
        report.curves = curves_regression(answers)
    else:
        classify_report(report, answers, questions)
    if questions.fairness:
        report.fairness = fairness_compare(answers, frame, questions.fairness)
    if questions.explain and known:
        explain_report(report, model, frame, replace(judge, metric=metric), questions.threshold)
    lost = {item.feature: max(item.loss, 0) for item in report.losses}
    total = sum(lost.values()) or 1
    report.warnings = warnings_find(
        Subject(
            answers=answers,
            rows=frame,
            metric=metric,
            metrics=metrics,
            before=model.metrics,
            weights={name: loss / total for name, loss in lost.items()},
        )
    )
    return report


def forecast_report(
    answers: Answers, frame: pl.DataFrame, judge: Judge, metrics: dict[str, float], questions: Questions
) -> Report:
    """What the forecasts of a model were beside what came, each from what had been known before it."""
    model = answers.model
    assert model.timeline
    panel = panel_build(model.timeline, frame)
    report = Report(
        rows=answers.rows.height,
        metric=metric_main(metrics, model.manifest.metric if model.manifest else ""),
        minimized=[name for name in metrics if name in judge.minimized],
        outcomes=model.outcomes,
        groups=groups_measure(answers, answers.rows, questions.groups),
        curves=curves_regression(answers),
        recorded=answers.recorded,
        forecast=forecasting_describe(model, panel, answers.rows),
    )
    learned = model.timeline.until
    if learned and not answers.recorded and answers.rows[model.timeline.time].cast(pl.Datetime("us")).min() <= learned:  # type: ignore[operator]
        message = (
            f"The model has learned from the {model.timeline.pace.word}s that measure it here, so its metrics are too "
            "good. Use newer rows"
        )
        report.warnings = [Finding(code="seen_rows", message=message)]
    return report


def classify_report(report: Report, answers: Answers, questions: Questions) -> None:
    from sklearn.metrics import confusion_matrix

    labels = answers.model.classes
    if len(labels) <= 20:
        counts = confusion_matrix(answers.truth, answers.predicted, labels=labels).tolist()
        report.confusion = {"labels": [str(label) for label in labels], "counts": counts}
        found = curves_classes(answers)
        if answers.binary:
            report.curves = found.get(str(labels[1]), {})
        else:
            report.class_curves = found
    if answers.binary and answers.scores is not None:
        report.threshold = questions.threshold or 0.5
        report.thresholds = thresholds_count(answers, report.threshold)
        report.profit = questions.profit


def explain_report(report: Report, model: Model, frame: pl.DataFrame, judge: Judge, threshold: float | None) -> None:
    """What takes many predictions, on a part of the rows."""
    report.losses = importance_permuted(model, sample_take(frame, 2_000), judge, threshold)
    report.effects = effects_compute(model, sample_take(frame, 200))
    strongest = [item.feature for item in report.losses[:EXPLAINED]]
    report.dependence = dependence_compute(model, sample_take(frame, 300), strongest)
