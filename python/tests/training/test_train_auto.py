"""Several algorithms that are compared in one transform."""

import sys
from typing import Any

import polars as pl
import pytest

from datenstrecke.errors import DefinitionError
from datenstrecke.training import train_auto
from datenstrecke.training.train_auto import TrainAuto
from tests.conftest import LAB_ROWS, Folder, train
from tests.training.conftest import Learn

AUTO = "type: train_auto, target: ok, exclude: [y, level]"


def names(found: dict[str, Any]) -> list[str]:
    return [entry["name"] for entry in found["report"]["leaderboard"]]


def chosen(**settings: Any) -> list[str | None]:
    return [item.name for item in TrainAuto.model_validate({"target": "ok", "outputs": {}, **settings}).chosen()]


def test_the_best_of_several_algorithms_is_kept(lab: Folder) -> None:
    fields = f"{AUTO}, algorithms: [baseline, linear, decision_tree], validation: {{folds: 3}}"
    manifest = train(lab, f"  fit: {{{fields}, inputs: {{data: lab}}, outputs: {{model: m}}}}\n")
    board = manifest["report"]["leaderboard"]
    assert names(manifest)[-1] == "baseline"
    scores = [entry["metrics"]["roc_auc"] for entry in board]
    assert scores == sorted(scores, reverse=True)
    assert manifest["model"]["recipe"]["members"] == board[0]["members"]
    assert [len(entry["folds"]) for entry in board] == [3, 3, 3]
    # What chose the best cannot measure it, so one fold is kept for that.
    assert len(manifest["report"]["folds"]) == 1


def test_each_algorithm_searches_its_own_space(learn: Learn) -> None:
    found = learn(f"{AUTO}, algorithms: [linear, decision_tree], tune: {{trials: 3}}, metric: log_loss")
    tried = [(trial["candidate"], set(trial["params"])) for trial in found["report"]["trials"]]
    # The first of the three trials is the algorithm as it comes.
    assert tried == [("linear", {"alpha"})] * 2 + [("decision_tree", {"max_depth", "min_samples_leaf"})] * 2
    board = found["report"]["leaderboard"]
    assert board[0] == min(board, key=lambda entry: entry["metrics"]["log_loss"])
    assert {entry["trials"] for entry in board} == {3}
    assert found["model"]["params"] == board[0]["members"][0]["params"]


@pytest.mark.parametrize("ensemble", ["blend", "stack"])
def test_the_best_also_compete_together(learn: Learn, ensemble: str) -> None:
    fields = "type: train_auto, target: level, exclude: [y, ok], algorithms: [linear, decision_tree, baseline]"
    found = learn(f"{fields}, ensemble: {ensemble}")
    [entry] = [entry for entry in found["report"]["leaderboard"] if entry["ensemble"]]
    assert (entry["name"], {member["name"] for member in entry["members"]}) == (ensemble, {"decision_tree", "linear"})


def test_an_algorithm_that_fails_is_left_out(learn: Learn) -> None:
    # In the end, three rows are left to learn from. That is fewer than the neighbors that are asked.
    few = LAB_ROWS.filter(pl.col("x").is_between(19, 22)).head(40)
    found = learn(f"{AUTO}, algorithms: [knn, baseline], validation: {{holdout: 0.7}}, metric: accuracy", few)
    assert names(found) == ["baseline"]


def test_a_preset_chooses_algorithms_that_can_do_what_is_asked(learn: Learn) -> None:
    assert {*names(learn(f"{AUTO}, preset: interpretable, tune: {{trials: 1}}"))} == {
        "linear",
        "lasso",
        "decision_tree",
    }
    assert chosen(preset="interpretable", monotonic={"x": "increasing"}) == ["decision_tree"]
    assert "knn" in chosen(preset="best")
    assert "knn" not in chosen(preset="best", balance="weights")


def test_an_algorithm_that_is_not_installed(lab: Folder, monkeypatch: pytest.MonkeyPatch) -> None:
    # An entry of None makes Python say that there is no such module.
    monkeypatch.setitem(sys.modules, "xgboost", None)
    monkeypatch.setattr(train_auto, "find_spec", lambda package: None if package == "xgboost" else package)
    named = TrainAuto.model_validate({"target": "ok", "outputs": {}, "algorithms": ["xgboost"]})
    with pytest.raises(DefinitionError, match=r"Cannot import the estimator xgboost\.XGBClassifier") as caught:
        named.settings_check(None)  # type: ignore[arg-type]
    assert caught.value.field == "algorithms"
    assert "xgboost" not in chosen(preset="best")
