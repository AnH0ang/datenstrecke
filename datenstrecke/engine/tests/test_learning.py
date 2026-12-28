"""The parts that a model is made of, each on its own."""

import sys
from itertools import pairwise

import numpy as np
import polars as pl
import pytest

from datenstrecke.engine.learning.algorithms import ALGORITHMS, Algorithm
from datenstrecke.engine.learning.answers import Answers
from datenstrecke.engine.learning.balance import oversample
from datenstrecke.engine.learning.estimators import estimator_class, estimator_defaults
from datenstrecke.engine.learning.fitting import recipe_fit
from datenstrecke.engine.learning.importance import importance_compute
from datenstrecke.engine.learning.interval import Interval
from datenstrecke.engine.learning.metrics import metrics_measure
from datenstrecke.engine.learning.model import Model
from datenstrecke.engine.learning.recipe import Member, Recipe
from datenstrecke.engine.learning.tuning import search, space_parse
from datenstrecke.engine.learning.validation import Validation

COMPARED = [item for item in ALGORITHMS if item.name != "baseline"]


def rows_make(count: int = 400) -> pl.DataFrame:
    random = np.random.default_rng(1)
    x, noise = random.normal(size=count), random.normal(size=count)
    plan = random.choice(["free", "basic", "pro"], count)
    amount = 3 * x + (plan == "pro") * 2 + noise * 0.3
    return pl.DataFrame(
        {
            "x": x,
            "noise": noise,
            "plan": plan,
            "amount": amount,
            "ok": amount > 0.5,
            "level": np.where(amount < -1, "low", np.where(amount < 1, "mid", "high")),
        }
    )


# Few trees on one core, because the tests run side by side.
SMALL = {
    "lightgbm": {"n_estimators": 40, "n_jobs": 1},
    "xgboost": {"n_estimators": 40, "n_jobs": 1},
    "catboost": {"iterations": 40, "thread_count": 1},
}


def recipe_make(algorithm: Algorithm, target: str, **more: object) -> Recipe:
    params = {**algorithm.params, **SMALL.get(algorithm.name, {})}
    fixed = estimator_defaults(algorithm.estimator, 0)
    member = Member(name=algorithm.name or "other", estimator=algorithm.estimator, params=params, fixed=fixed)
    return Recipe.model_validate({"target": target, "features": ["x", "noise", "plan"], "members": [member], **more})


def model_make(recipe: Recipe, rows: pl.DataFrame, task: str = "classification") -> Model:
    return Model(recipe_fit(recipe, rows, task), recipe.features, recipe.target)  # type: ignore[arg-type]


def installed(algorithm: Algorithm) -> Algorithm:
    pytest.importorskip(algorithm.estimator.split(".")[0])
    return algorithm


@pytest.mark.parametrize("algorithm", COMPARED, ids=lambda item: item.estimator.split(".")[-1])
def test_every_algorithm_learns(algorithm: Algorithm) -> None:
    algorithm = installed(algorithm)
    rows, new = rows_make(), rows_make(500).tail(100)
    for target in ["ok", "level"] if algorithm.task == "classification" else ["amount"]:
        model = model_make(recipe_make(algorithm, target), rows, algorithm.task)
        assert model.task == algorithm.task
        metrics = metrics_measure(Answers.of(model, new))
        assert metrics["r2" if target == "amount" else "roc_auc"] > 0.85, metrics
        assert model.predict(new).schema["prediction"] == (rows.schema[target])


@pytest.mark.parametrize("algorithm", COMPARED, ids=lambda item: item.estimator.split(".")[-1])
def test_every_space_can_be_searched(algorithm: Algorithm) -> None:
    rows, target = rows_make(120), "ok" if algorithm.task == "classification" else "amount"
    known = estimator_class(installed(algorithm).estimator)().get_params()
    if "catboost" not in algorithm.estimator:
        assert {*algorithm.space, *algorithm.params} <= {*known}

    def score(params: dict) -> float:
        recipe = recipe_make(algorithm, target).tuned(params)
        return metrics_measure(Answers.of(model_make(recipe, rows, algorithm.task), rows)).get("accuracy", 0)

    search(score, space_parse(algorithm.space), minimize=False, trials=2, seconds=None, seed=0)


@pytest.mark.parametrize("ensemble", ["blend", "stack"])
@pytest.mark.parametrize("target", ["ok", "level", "amount"])
def test_an_ensemble_is_as_good_as_its_members(ensemble: str, target: str) -> None:
    rows, new = rows_make(), rows_make(500).tail(100)
    task = "regression" if target == "amount" else "classification"
    chosen = [item for item in ALGORITHMS if item.task == task and item.name in ("linear", "lightgbm")]
    members = [recipe_make(item, target).members[0] for item in chosen]
    recipe = recipe_make(chosen[0], target, ensemble=ensemble, members=members)
    model = model_make(recipe, rows, task)
    assert metrics_measure(Answers.of(model, new))["r2" if task == "regression" else "roc_auc"] > 0.9
    importance = dict(importance_compute(model))
    assert sum(importance.values()) == pytest.approx(1)
    assert max(importance, key=lambda name: importance[name]) == "x"
    assert model.classes == sorted(set(rows[target])) if task == "classification" else model.classes == []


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
    assert (made.min(), made.max()) >= (100, 100)
    assert made.max() <= 119
    # A repeated row is one of the table, and a made one lies between two of them.
    assert (len(np.unique(made, axis=0)) > 10) == smote
    assert weighed[100:].min() >= 90


def test_balanced_weights_find_more_of_the_rare_class() -> None:
    rows = rows_make(1000).with_columns(ok=pl.col("amount") > 3.5)
    [linear] = [item for item in ALGORITHMS if item.name == "linear" and item.task == "classification"]
    recalls = {
        balance: metrics_measure(Answers.of(model_make(recipe_make(linear, "ok", balance=balance), rows), rows))[
            "recall"
        ]
        for balance in (None, "weights", "oversample", "smote")
    }
    assert all(recall > recalls[None] for balance, recall in recalls.items() if balance)


def test_the_weight_of_a_row_counts() -> None:
    rows = pl.DataFrame({"x": [0.0, 0.0], "noise": [0.0, 0.0], "plan": ["a", "a"], "amount": [0.0, 10.0], "w": [1, 9]})
    member = Member(name="mean", estimator="sklearn.dummy.DummyRegressor")
    recipe = Recipe(target="amount", features=["x"], members=[member], weight="w")
    assert model_make(recipe, rows, "regression").predict(rows)["prediction"].to_list() == [9.0, 9.0]


def test_an_interval_holds_the_share_it_promises() -> None:
    random = np.random.default_rng(0)

    def draw(count: int) -> tuple[np.ndarray, np.ndarray]:
        predicted = random.uniform(0, 100, count)
        return predicted + random.normal(size=count) * (1 + predicted / 10), predicted

    interval = Interval.learn(0.9, *draw(4000))
    truth, predicted = draw(20_000)
    low, high = interval.around(predicted)
    assert ((low <= truth) & (truth <= high)).mean() == pytest.approx(0.9, abs=0.02)
    # The errors grow with the prediction, and the interval with them.
    assert (high - low)[predicted > 90].mean() > 3 * (high - low)[predicted < 10].mean()


def test_an_interval_of_the_same_prediction_for_every_row() -> None:
    interval = Interval.learn(0.8, np.arange(300.0), np.full(300, 150.0))
    low, high = interval.around(np.array([150.0]))
    assert (low[0], high[0]) == (pytest.approx(29, abs=1.5), pytest.approx(270, abs=1.5))


def test_time_is_never_turned_around() -> None:
    days = pl.DataFrame({"day": [day // 3 for day in range(90)], "y": [0, 1] * 45}).sample(
        fraction=1, shuffle=True, seed=1
    )
    for rule, count in ((Validation(folds=4, order="day"), 4), (Validation(holdout=0.2, order="day"), 1)):
        parts = rule.divide(days, "y", "classification", 0)
        assert len(parts) == count
        assert all(rest["day"].max() < held["day"].min() for rest, held in parts)
    assert parts[0][1].height == 18


def test_a_group_is_never_on_both_sides() -> None:
    rows = pl.DataFrame(
        {"who": [i % 30 for i in range(300)], "where": ["a", "b"] * 150, "y": [i % 2 for i in range(300)]}
    )
    for rule in (Validation(folds=5, by=["who"]), Validation(holdout=0.2, by=["who", "where"])):
        for task in ("classification", "regression"):
            for rest, held in rule.divide(rows, "y", task, 0):  # type: ignore[arg-type]
                assert rest.join(held, on=rule.by, how="semi").is_empty()
                assert held.height


def test_a_stored_model_is_made_of_public_classes_only() -> None:
    import pickle

    rows = rows_make(200)
    chosen = [
        item for item in ALGORITHMS if item.task == "classification" and item.name in ("linear", "xgboost", "svm")
    ]
    members = [recipe_make(item, "level").members[0] for item in chosen if item.estimator.split(".")[0] in sys.modules]
    recipe = recipe_make(chosen[0], "level", ensemble="stack", members=members)
    assert b"datenstrecke" not in pickle.dumps(recipe_fit(recipe, rows, "classification"))
