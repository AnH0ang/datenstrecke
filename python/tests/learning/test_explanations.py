"""Which features matter, and what each of them does."""

from collections.abc import Callable

import numpy as np
import polars as pl
import pytest

from datenstrecke.learning.effects import dependence_compute, effects_compute
from datenstrecke.learning.features import matrix
from datenstrecke.learning.importance import importance_permuted
from datenstrecke.learning.judge import Judge
from datenstrecke.learning.model import Model
from datenstrecke.learning.reasons import reasons_give
from datenstrecke.learning.shapley import contributions
from tests.learning.samples import CUSTOMERS, FEATURES, leaves, level, value


@pytest.mark.parametrize("made", [leaves, level, value], ids=["two classes", "three classes", "a number"])
def test_contributions_add_up_to_the_prediction(made: Callable[[], Model]) -> None:
    model = made()
    rows = matrix(CUSTOMERS.head(30), FEATURES)
    base, shares = contributions(model.outputs, rows, matrix(CUSTOMERS, FEATURES))
    np.testing.assert_allclose(base + shares.sum(axis=1), model.outputs(rows), atol=1e-9)
    assert abs(shares[:, FEATURES.index("noise")]).max() < 0.05 * abs(shares).max()


def test_contributions_of_a_linear_model_are_its_terms() -> None:
    rows, everyone = matrix(CUSTOMERS.head(20), FEATURES), matrix(CUSTOMERS, FEATURES)
    _, shares = contributions(value().outputs, rows, everyone, orders=200)
    expected = 3 * (rows["spend"] - everyone["spend"].mean()).to_numpy()
    np.testing.assert_allclose(shares[:, 0, 0], expected, atol=6)


def test_reasons_name_what_moved_a_row() -> None:
    row = pl.DataFrame({"spend": [5.0], "age": [30], "plan": ["pro"], "noise": [1.0]})
    (first, second), *_ = reasons_give(leaves(), row, 2).to_list()
    assert (first["feature"], first["value"]) == ("spend", "5.0")
    assert first["effect"] > 0.3
    assert abs(second["effect"]) <= abs(first["effect"])
    assert reasons_give(leaves(), row.clear(), 2).len() == 0


def test_the_loss_and_the_effect_find_the_features_that_matter() -> None:
    losses = importance_permuted(leaves(), CUSTOMERS, Judge("roc_auc"))
    assert [item.feature for item in losses[:2]] == ["spend", "plan"]
    assert losses[-1].loss == pytest.approx(0, abs=1e-3)
    # Of an error, more is worse, and the feature that matters still comes first.
    assert importance_permuted(value(), CUSTOMERS, Judge("rmse"))[0].feature == "spend"
    # A function of the project says itself whether less of it is better.
    own = Judge("missed", {"missed": lambda rows: (rows["leaves"] & ~rows["prediction"]).mean()}, frozenset({"missed"}))
    assert [item.feature for item in importance_permuted(leaves(), CUSTOMERS, own)[:2]] == ["spend", "plan"]
    effects = {item.feature: item for item in effects_compute(leaves(), CUSTOMERS.head(50))}
    assert next(iter(effects)) == "spend"
    assert len(effects["spend"].points) == 50
    # A text has no rank.
    assert effects["plan"].points[0][1] is None


def test_dependence_follows_the_feature() -> None:
    spend, plan = dependence_compute(value(), CUSTOMERS, ["spend", "plan"])
    rises = np.diff(spend.average[""]) / np.diff(spend.values)
    np.testing.assert_allclose(rises, 3, atol=0.01)
    assert (plan.values, len(spend.lines[0])) == (["basic", "free", "pro"], len(spend.values))
    [several] = dependence_compute(level(), CUSTOMERS, ["spend"])
    assert (list(several.average), several.lines) == (["low", "mid", "top"], [])
