"""The curves and tables that an evaluation records."""

import polars as pl
import pytest
from sklearn.dummy import DummyClassifier

from datenstrecke.learning.answers import Answers
from datenstrecke.learning.fairness import Fairness, fairness_compare, ratio
from datenstrecke.learning.groups import groups_count, groups_name
from datenstrecke.learning.judge import Judge
from datenstrecke.learning.metrics import metrics_measure
from datenstrecke.learning.model import Model
from datenstrecke.learning.profit import Profit
from datenstrecke.learning.report import Questions, Report, model_report
from datenstrecke.learning.thresholds import thresholds_count
from tests.learning.samples import CUSTOMERS, LOGISTIC, TREE, fitted, level, value


def said(truth: list[bool], predicted: list[bool]) -> Answers:
    """Some predictions, whatever made them."""
    model = Model(DummyClassifier().fit([[0], [0]], [False, True]), [], "truth")
    return Answers(model, pl.DataFrame({"truth": truth, "prediction": predicted}))


def reported(model: Model) -> Report:
    answers = Answers.of(model, CUSTOMERS)
    return model_report(answers, CUSTOMERS, Judge(""), metrics_measure(answers), Questions(explain=False))


def test_the_counts_at_a_threshold_give_its_metrics() -> None:
    noisy = fitted(LOGISTIC, "leaves", C=0.0001)
    counts = {row[0]: row[1:] for row in thresholds_count(Answers.of(noisy, CUSTOMERS), 0.415)}
    assert len(counts) == 100
    for at in (0.3, 0.415, 0.6):
        tp, fp, fn, tn = counts[at]
        assert tp + fp + fn + tn == 400
        assert (tp + tn) / 400 == metrics_measure(Answers.of(noisy, CUSTOMERS, at))["accuracy"]


def test_profit_is_an_average_per_row() -> None:
    answers = said([True, True, False, False], [True, False, True, False])
    profit = Profit(true_positive=100, false_positive=-10, false_negative=-50, true_negative=2)
    assert profit.average(answers) == pytest.approx((100 - 10 - 50 + 2) / 4)
    with pytest.raises(ValueError, match="at least one value"):
        Profit()


def test_groups_cut_numbers_and_count_small_ones_together() -> None:
    quarters = groups_name(pl.Series("x", [*range(100), None])).value_counts(sort=True)
    assert set(quarters["x"]) == {"up to 25", "25 to 50", "50 to 74", "over 74", "(empty)"}
    many = groups_name(pl.Series("x", [f"g{i % 30}" for i in range(300)] + ["g1"] * 5))
    assert (many.n_unique(), "(others)" in many) == (21, True)
    days = pl.Series("x", [2, 10, 2, 10, 10, 1])
    assert groups_count(days, groups_name(days)) == [("1", 1), ("2", 2), ("10", 3)]
    texts = pl.Series("x", ["b", "a", "a", None])
    assert groups_count(texts, groups_name(texts)) == [("a", 2), ("(empty)", 1), ("b", 1)]


def test_fairness_divides_the_lowest_rate_by_the_highest() -> None:
    predicted = [True, True, False, False] * 10 + [True, False, False, False] * 10
    answers = said([True, True, False, False] * 20, predicted)
    frame = pl.DataFrame({"sex": ["m"] * 40 + ["f"] * 40})
    [found] = fairness_compare(answers, frame, Fairness(columns=["sex"]))
    rates = {group.value: (group.selected, group.found, group.right) for group in found.groups}
    assert rates == {"m": (0.5, 1, 1), "f": (0.25, 0.5, 1)}
    assert found.measures == {
        "demographic_parity": 0.5,
        "equal_opportunity": 0.5,
        "equalized_odds": 0.5,
        "predictive_parity": 1,
    }


def test_tiny_rates_are_alike() -> None:
    assert (ratio([0.0, 0.01]), ratio([0.0, 0.5]), ratio([0.4, None, 0.5]), ratio([0.4])) == (1, 0, 0.8, None)


def test_every_class_of_several_has_its_curves() -> None:
    report = reported(level())
    assert (report.curves, list(report.class_curves)) == ({}, ["low", "mid", "top"])
    assert [score.label for score in report.classes] == ["low", "mid", "top"]
    assert set(report.class_curves["low"]) == {"roc", "precision_recall", "calibration", "gain", "lift", "density"}
    # The cumulative gain ends when every row is taken, and the lift ends at chance.
    assert (report.class_curves["low"]["gain"][-1], report.class_curves["low"]["lift"][-1]) == ([1, 1], [1, 1])
    assert (report.thresholds, report.losses) == ([], [])


def test_a_regression_has_curves_and_no_classes() -> None:
    report = reported(value())
    assert report.curves
    assert (report.outcomes, report.classes, report.confusion, report.threshold) == ([""], [], None, None)


def test_mistakes_are_found_where_the_model_is_blind() -> None:
    report = reported(fitted(TREE, "leaves", ["spend", "plan"], max_depth=1))
    assert report.mistakes
    nodes = report.mistakes.nodes
    worst = max(nodes, key=lambda node: node.value or 0)
    path, place = [], nodes.index(worst)
    while (parent := nodes[place].parent) is not None:
        path.append(nodes[place].rule)
        place = parent
    assert "plan is free" in path
    assert (worst.value or 0) > 0.9
