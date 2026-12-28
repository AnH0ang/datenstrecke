"""The curves of an evaluation. Each is a list of points: the place on the axis, then one value per line."""

from typing import Any

from datenstrecke.engine.learning.answers import Answers
from datenstrecke.engine.learning.numbers import curve

type Curves = dict[str, list[list[float]]]

BINS = 25


def curves_compute(positive: Any, scores: Any) -> Curves:
    """How well a probability tells the rows of one class from all others."""
    import numpy
    from sklearn import metrics
    from sklearn.calibration import calibration_curve

    false_rate, true_rate, _ = metrics.roc_curve(positive, scores)
    precision, recall, _ = metrics.precision_recall_curve(positive, scores)
    observed, expected = calibration_curve(positive, scores, n_bins=10, strategy="quantile")
    # From the highest probability down: which share of the class is found in which share of the rows.
    found = numpy.cumsum(positive[numpy.argsort(-scores, kind="stable")]) / positive.sum()
    share = numpy.arange(1, len(found) + 1) / len(found)
    edges = numpy.linspace(0, 1, BINS + 1)
    inside, outside = (numpy.histogram(scores[rows], edges)[0] / rows.sum() for rows in (positive, ~positive))
    return {
        "roc": curve(false_rate, true_rate),
        "precision_recall": curve(recall[::-1], precision[::-1]),
        "calibration": curve(expected, observed),
        "gain": [[0.0, 0.0], *curve(share, found)],
        # The first few rows alone jump up and down and would set the scale for all others.
        "lift": curve(*(values[max(len(share) // 100, 9) :] for values in (share, found / share))),
        "density": curve((edges[1:] + edges[:-1]) / 2, inside, outside),
    }


def curves_regression(answers: Answers) -> Curves:
    """What a regression says beside the truth, and how its errors are spread."""
    import numpy

    residuals = answers.truth - answers.predicted
    counts, edges = numpy.histogram(residuals, BINS)
    return {
        "actual_predicted": curve(answers.truth, answers.predicted, points=300),
        "residuals": curve(answers.predicted, residuals, points=300),
        "residual_density": curve((edges[1:] + edges[:-1]) / 2, counts / len(residuals)),
    }


def errors_spread(answers: list[Answers]) -> list[list[list[float]]]:
    """How the errors of several regressions are spread, over the same parts of the axis."""
    import numpy

    residuals = [item.truth - item.predicted for item in answers]
    edges = numpy.histogram_bin_edges(numpy.concatenate(residuals), BINS)
    counts = [numpy.histogram(item, edges)[0] / len(item) for item in residuals]
    return [curve((edges[1:] + edges[:-1]) / 2, count) for count in counts]


def curves_classes(answers: Answers) -> dict[str, Curves]:
    """The curves of each class against all others. A class without a row, or with every row, has none."""
    if answers.scores is None:
        return {}
    places = {label: answers.truth == label for label in answers.model.classes}
    return {
        str(label): curves_compute(positive, answers.scores[:, index])
        for index, (label, positive) in enumerate(places.items())
        if 0 < positive.sum() < len(positive)
    }
