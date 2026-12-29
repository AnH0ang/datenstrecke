"""What a recipe can ask for besides an estimator."""

from itertools import pairwise

import numpy as np
import polars as pl
import pytest

from datenstrecke.learning.answers import Answers
from datenstrecke.learning.balance import oversample
from datenstrecke.learning.features import features_lost
from datenstrecke.learning.fitting import recipe_fit
from datenstrecke.learning.importance import importance_compute
from datenstrecke.learning.metrics import metrics_measure
from datenstrecke.learning.recipe import Member, Recipe
from tests.learning.samples import SMALL, algorithm_of, model_make, recipe_make, rows_make


@pytest.mark.parametrize("ensemble", ["blend", "stack"])
@pytest.mark.parametrize("target", ["ok", "level", "amount"])
def test_an_ensemble_is_as_good_as_its_members(ensemble: str, target: str) -> None:
    rows, new = rows_make(), rows_make(500).tail(100)
    task = "regression" if target == "amount" else "classification"
    chosen = [algorithm_of(name, task) for name in ("linear", "lightgbm")]
    members = [recipe_make(item, target).members[0] for item in chosen]
    model = model_make(recipe_make(chosen[0], target, ensemble=ensemble, members=members), rows, task)
    assert metrics_measure(Answers.of(model, new))["r2" if task == "regression" else "roc_auc"] > 0.9
    importance = dict(importance_compute(model))
    assert sum(importance.values()) == pytest.approx(1)
    assert max(importance, key=lambda name: importance[name]) == "x"
    assert model.classes == (sorted(set(rows[target])) if task == "classification" else [])


@pytest.mark.parametrize(
    "path",
    [
        "lightgbm.LGBMClassifier",
        "xgboost.XGBClassifier",
        "catboost.CatBoostClassifier",
        "sklearn.ensemble.RandomForestClassifier",
        "sklearn.ensemble.HistGradientBoostingClassifier",
    ],
)
def test_a_monotonic_feature_never_turns(path: str) -> None:
    pytest.importorskip(path.split(".")[0])
    rows = rows_make().with_columns(ok=(pl.col("x") > 0) ^ (pl.col("noise") > 1))
    member = Member(name="trees", estimator=path, params=SMALL.get(path.split(".")[0], {}))
    recipe = Recipe(target="ok", features=["plan", "x", "noise"], members=[member], monotonic={"x": "increasing"})
    line = pl.DataFrame({"x": np.linspace(-3, 3, 200), "noise": 1.5, "plan": "pro"})
    scores = model_make(recipe, rows).predict(line)["probability"].to_list()
    assert all(after >= before - 1e-9 for before, after in pairwise(scores))


@pytest.mark.parametrize("smote", [False, True])
def test_rare_classes_get_as_many_rows(smote: bool) -> None:
    table = np.vstack([np.zeros((90, 2)), np.arange(20).reshape(10, 2) + 100.0])
    labels, weights = np.array(["often"] * 90 + ["rare"] * 10), np.arange(100.0)
    more, named, weighed = oversample(table, labels, weights, smote=smote, seed=0)
    assert np.unique(named, return_counts=True)[1].tolist() == [90, 90]
    made = more[100:]
    assert (named[100:] == "rare").all()
    assert made.min() >= 100
    assert made.max() <= 119
    # A repeated row is one of the table, and a made one lies between two of them.
    assert (len(np.unique(made, axis=0)) > 10) == smote
    assert weighed is not None
    assert weighed[100:].min() >= 90


def test_balanced_weights_find_more_of_the_rare_class() -> None:
    rows, linear = rows_make(1000).with_columns(ok=pl.col("amount") > 3.5), algorithm_of("linear")

    def recall(balance: str | None) -> float:
        model = model_make(recipe_make(linear, "ok", balance=balance), rows)
        return metrics_measure(Answers.of(model, rows))["recall"]

    assert min(recall(balance) for balance in ("weights", "oversample", "smote")) > recall(None)


def test_the_weight_of_a_row_counts() -> None:
    rows = pl.DataFrame({"x": [0.0, 0.0], "amount": [0.0, 10.0], "w": [1, 9]})
    member = Member(name="mean", estimator="sklearn.dummy.DummyRegressor")
    recipe = Recipe(target="amount", features=["x"], members=[member], weight="w")
    assert model_make(recipe, rows, "regression").predict(rows)["prediction"].to_list() == [9.0, 9.0]


def test_text_without_a_frequent_value_is_lost() -> None:
    rows = pl.DataFrame(
        {
            "note": [f"order {i} is late" for i in range(300)],
            "plan": ["free", "basic", "pro"] * 100,
            "x": [float(i) for i in range(300)],
            "ok": [i % 2 == 0 for i in range(300)],
        }
    )
    assert features_lost(rows, ["note", "plan", "x"]) == ["note"]
    member = Member(name="linear", estimator="sklearn.linear_model.LogisticRegression")
    recipe = Recipe(target="ok", features=["note", "plan", "x"], members=[member])
    names = recipe_fit(recipe, rows, "classification")[:-1].get_feature_names_out().tolist()
    assert names == ["x", "note_infrequent_sklearn", "plan_basic", "plan_free", "plan_pro"]
