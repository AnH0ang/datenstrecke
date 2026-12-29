"""Every algorithm that the forms offer can learn, and be searched."""

import pickle

import pytest

from datenstrecke.learning.algorithms import ALGORITHMS, Algorithm
from datenstrecke.learning.answers import Answers
from datenstrecke.learning.estimators import estimator_class
from datenstrecke.learning.fitting import recipe_fit
from datenstrecke.learning.metrics import metrics_measure
from datenstrecke.learning.tuning import search, space_parse
from tests.learning.samples import algorithm_of, installed, model_make, recipe_make, rows_make

COMPARED = [item for item in ALGORITHMS if item.name != "baseline"]


def called(algorithm: Algorithm) -> str:
    return f"{algorithm.name}-{algorithm.estimator.split('.')[-1]}"


@pytest.mark.parametrize("algorithm", COMPARED, ids=called)
def test_every_algorithm_learns(algorithm: Algorithm) -> None:
    algorithm = installed(algorithm)
    rows, new = rows_make(), rows_make(500).tail(100)
    for target in ["ok", "level"] if algorithm.task == "classification" else ["amount"]:
        model = model_make(recipe_make(algorithm, target), rows, algorithm.task)
        assert model.task == algorithm.task
        metrics = metrics_measure(Answers.of(model, new))
        assert metrics["r2" if target == "amount" else "roc_auc"] > 0.85, metrics
        assert model.predict(new).schema["prediction"] == rows.schema[target]


@pytest.mark.parametrize("algorithm", COMPARED, ids=called)
def test_every_space_can_be_searched(algorithm: Algorithm) -> None:
    rows, target = rows_make(120), "ok" if algorithm.task == "classification" else "amount"
    known = estimator_class(installed(algorithm).estimator)().get_params()
    if "catboost" not in algorithm.estimator:
        assert {*algorithm.space, *algorithm.params} <= {*known}

    def score(params: dict) -> float:
        recipe = recipe_make(algorithm, target).tuned(params)
        return metrics_measure(Answers.of(model_make(recipe, rows, algorithm.task), rows)).get("accuracy", 0)

    search(score, space_parse(algorithm.space), minimize=False, trials=2, seconds=None, seed=0)


def test_a_stored_model_is_made_of_public_classes_only() -> None:
    pytest.importorskip("xgboost")
    chosen = [algorithm_of(name) for name in ("linear", "xgboost", "svm")]
    members = [recipe_make(item, "level").members[0] for item in chosen]
    recipe = recipe_make(chosen[0], "level", ensemble="stack", members=members)
    assert b"datenstrecke" not in pickle.dumps(recipe_fit(recipe, rows_make(200), "classification"))
