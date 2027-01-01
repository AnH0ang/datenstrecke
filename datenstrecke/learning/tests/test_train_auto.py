"""Several algorithms compared in one transform, and the settings that every way of training shares."""

import sys

import polars as pl
import pytest

from datenstrecke.learning.fitting import recipe_fit
from datenstrecke.learning.judge import Judge
from datenstrecke.learning.model import Model
from datenstrecke.learning.recipe import Member, Recipe
from datenstrecke.projects.tests.folders import LAB, SCORE, Folder, train
from datenstrecke.snapshots.manifest import Manifest
from datenstrecke.transforms import train_auto
from datenstrecke.transforms.train import Train

WIRED = "inputs: {data: lab}, outputs: {model: m}"
TREE = "tree.DecisionTreeClassifier"


def auto(fields: str) -> str:
    return f"  fit: {{type: train_auto, {WIRED}, target: ok, exclude: [y, level], {fields}}}\n"


def tree(fields: str, kind: str = "Classifier") -> str:
    return f"  fit: {{type: train, {WIRED}, estimator: sklearn.tree.DecisionTree{kind}, {fields}}}\n"


def names(manifest: Manifest) -> list[str]:
    assert manifest.report
    return [entry.name for entry in manifest.report.leaderboard]


def test_the_best_of_several_algorithms_is_kept(lab: Folder) -> None:
    manifest = train(lab, auto("algorithms: [baseline, linear, decision_tree], validation: {folds: 3}") + SCORE)
    report, model = manifest.report, manifest.model
    assert report
    assert model
    assert model.recipe
    assert names(manifest)[-1] == "baseline"
    scores = [entry.metrics["roc_auc"] for entry in report.leaderboard]
    assert scores == sorted(scores, reverse=True)
    assert model.recipe.members == report.leaderboard[0].members
    assert [len(entry.folds) for entry in report.leaderboard] == [3, 3, 3]
    # What chose the best cannot measure it, so one fold is kept for that.
    assert len(report.folds) == 1
    assert lab.build(["p"])["score"] == "built"


def test_each_algorithm_searches_its_own_space(lab: Folder) -> None:
    manifest = train(lab, auto("algorithms: [linear, decision_tree], tune: {trials: 3}, metric: log_loss"))
    assert manifest.report
    assert manifest.model
    tried = [(trial.candidate, set(trial.params)) for trial in manifest.report.trials]
    # The first of the three trials is the algorithm as it comes.
    assert tried == [("linear", {"alpha"})] * 2 + [("decision_tree", {"max_depth", "min_samples_leaf"})] * 2
    best = min(manifest.report.leaderboard, key=lambda entry: entry.metrics["log_loss"])
    assert best == manifest.report.leaderboard[0]
    assert {entry.trials for entry in manifest.report.leaderboard} == {3}
    assert manifest.model.params == best.members[0].params


@pytest.mark.parametrize("ensemble", ["blend", "stack"])
def test_the_best_also_compete_together(lab: Folder, ensemble: str) -> None:
    fields = f"algorithms: [linear, decision_tree, baseline], ensemble: {ensemble}"
    manifest = train(lab, auto(fields).replace("target: ok", "target: level").replace("[y, level]", "[y, ok]") + SCORE)
    assert manifest.report
    [entry] = [entry for entry in manifest.report.leaderboard if entry.ensemble]
    assert (entry.name, {member.name for member in entry.members}) == (ensemble, {"decision_tree", "linear"})


def test_an_algorithm_that_fails_is_left_out(lab: Folder, caplog: pytest.LogCaptureFixture) -> None:
    steps = "ops: [{filter: 'x > 18 AND x < 23'}, {limit: 40}]"
    cut = f"  few: {{type: query, inputs: {{data: lab}}, outputs: {{data: small}}, {steps}}}\n"
    # In the end, three rows are left to learn from. That is fewer than the neighbors that are asked.
    fields = "algorithms: [knn, baseline], validation: {holdout: 0.7}, metric: accuracy"
    manifest = train(lab, cut + auto(fields).replace("data: lab", "data: small"))
    assert names(manifest) == ["baseline"]
    assert "knn is left out" in caplog.text


def test_presets(lab: Folder) -> None:
    manifest = train(lab, auto("preset: interpretable, tune: {trials: 1}"))
    assert {*names(manifest)} == {"linear", "lasso", "decision_tree"}
    lab.write("flows/main.yaml", LAB + auto("preset: interpretable, monotonic: {x: increasing}"))
    chosen = lab.project().transforms["fit"].chosen()  # type: ignore[attr-defined]
    assert [item.name for item in chosen] == ["decision_tree"]


def test_a_search_without_a_space_takes_the_usual_one(lab: Folder) -> None:
    manifest = train(lab, tree("target: ok, features: [x], params: {max_depth: 3}, tune: {trials: 2}"))
    assert manifest.model
    assert set(manifest.model.params) == {"max_depth", "min_samples_leaf"}
    assert manifest.model.params["max_depth"] == 3


def test_folds_and_classes_are_kept(lab: Folder) -> None:
    manifest = train(lab, tree("target: ok, features: [x], validation: {folds: 4, by: [g, x]}"))
    assert manifest.report
    folds = [fold["accuracy"] for fold in manifest.report.folds]
    assert len(folds) == 4
    assert manifest.metrics["accuracy"] == pytest.approx(sum(folds) / 4)
    assert [(item.label, item.rows) for item in manifest.report.classes] == [("False", 210), ("True", 190)]


def test_columns_with_a_task_of_their_own_are_no_features(lab: Folder) -> None:
    fields = "target: ok, exclude: [level], weight: y, validation: {holdout: 0.3, order: x}"
    lab.write("flows/main.yaml", LAB + tree(fields))
    assert lab.check().diagnostics == []
    transform = lab.project().transforms["fit"]
    schema = lab.frame("lab").collect_schema()
    assert transform.features_of(schema) == ["g"]  # type: ignore[attr-defined]
    named = transform.model_copy(update={"features": ["x", "g"], "exclude": []})
    assert named.features_of(schema) == ["x", "g"]  # type: ignore[attr-defined]


def test_calibrated_probabilities(lab: Folder) -> None:
    before = train(lab, tree("target: ok, features: [g]")).metrics["brier"]
    manifest = train(lab, tree("target: ok, features: [g], calibrate: isotonic, balance: smote") + SCORE)
    assert manifest.metrics["brier"] == pytest.approx(before, abs=0.03)
    assert manifest.report
    assert manifest.report.importance
    assert lab.build(["p"])["score"] == "built"


def test_an_interval_around_predictions(lab: Folder) -> None:
    fields = "target: y, features: [x], interval: 0.9, params: {max_depth: 3}, validation: {folds: 4}"
    measure = "  test: {type: evaluate, inputs: {model: m, data: lab}, outputs: {evaluation: e}}\n"
    flow = tree(fields, "Regressor") + SCORE + measure
    lab.write("flows/main.yaml", LAB + flow)
    # The columns are known before the first model.
    assert list(lab.check().schemas["p"])[-3:] == ["prediction", "prediction_low", "prediction_high"]
    train(lab, flow)
    lab.build(["p", "e"])
    rows = lab.frame("p").collect()
    assert (rows["prediction_low"] <= rows["prediction"]).all()
    assert (rows["prediction"] <= rows["prediction_high"]).all()
    measured = dict(lab.frame("e").collect().iter_rows())
    # The model has seen these rows, so it can only be closer than it promises.
    assert 0.9 <= measured["interval_coverage"] <= 1
    assert 0 < measured["interval_width"] < 40


METRICS = """\
import polars as pl

from datenstrecke import Loss


def profit(rows: pl.DataFrame) -> float:
    \"\"\"What the chosen rows are worth.\"\"\"
    return rows.filter("prediction")["y"].sum() - 40 * rows["prediction"].sum()


def cost(rows: pl.DataFrame) -> Loss:
    return (rows["ok"] != rows["prediction"]).sum() * 5.0


def untyped(rows):
    return 1.0
"""


def test_a_function_of_the_project_decides(lab: Folder) -> None:
    lab.write("steps/metrics.py", METRICS)
    wiring = "inputs: {model: m, data: lab}, outputs: {evaluation: e}"
    measure = f"  test: {{type: evaluate, {wiring}, metrics: ['steps.metrics:profit']}}\n"
    space = "tune: {trials: 4, space: {max_depth: {int: [1, 4]}}}"
    manifest = train(lab, tree(f"target: ok, features: [x], metric: 'steps.metrics:cost', {space}") + measure)
    assert manifest.model
    assert (manifest.model.metric, manifest.model.minimize, manifest.metrics["cost"]) == ("cost", True, 0)
    assert manifest.report
    best = min(trial.value for trial in manifest.report.trials)
    assert manifest.report.leaderboard[0].metrics["cost"] == best
    lab.build(["e"])
    assert "profit" in dict(lab.frame("e").collect().iter_rows())
    lab.replace("steps/metrics.py", "5.0", "6.0")
    steps = {name: lab.plan(["m", "e"]).step(name).reason for name in ("fit", "test")}
    assert steps["fit"] == "code changed"
    functions = lab.project().functions
    assert [name.split(":")[1] for name, step in functions.items() if step.measures] == ["profit", "cost"]


def test_explanations_follow_a_function_of_the_project(lab: Folder) -> None:
    lab.write("steps/metrics.py", METRICS)
    wiring = "inputs: {model: m, data: lab}, outputs: {evaluation: e}"
    measure = f"  test: {{type: evaluate, {wiring}, metrics: ['steps.metrics:cost'], groups: [g]}}\n"
    train(lab, tree("target: ok, features: [x, y], metric: 'steps.metrics:cost'") + measure)
    lab.build(["e"])
    manifest = lab.local().store().manifest_get("e", lab.local().current()["e"])
    assert manifest
    assert manifest.report
    assert (manifest.report.metric, manifest.report.minimized) == ("cost", ["log_loss", "brier", "cost"])
    # Without the feature that decides, more rows are wrong, so the cost rises.
    assert max(item.loss for item in manifest.report.losses) > 0
    assert "cost" not in manifest.report.groups[0].groups[0].metrics


def test_a_learning_curve_leaves_out_parts_that_are_too_small(caplog: pytest.LogCaptureFixture) -> None:
    rows = pl.DataFrame({"x": [float(i % 7) for i in range(200)], "ok": [i % 7 > 3 for i in range(200)]})
    wiring = {"type": "train", "outputs": {"model": "m"}, "target": "ok", "estimator": f"sklearn.{TREE}"}
    transform = Train.model_validate({**wiring, "learning_curve": True})

    def fit(learned: pl.DataFrame) -> Model:
        if learned.height < 60:
            raise ValueError("too few rows for five folds")
        recipe = Recipe(target="ok", features=["x"], members=[Member(name="one", estimator=f"sklearn.{TREE}")])
        return Model(recipe_fit(recipe, learned, "classification"), ["x"], "ok")

    found = transform.stages(fit, Judge("roc_auc"), (rows[:160], rows[160:]))
    assert [stage.rows for stage in found] == [80, 120, 160]
    assert "leaves out 16 rows: too few rows for five folds" in caplog.text


def test_a_split_by_time(lab: Folder) -> None:
    wiring = "inputs: {data: lab}, outputs: {old: old, new: new}"
    lab.write("flows/main.yaml", LAB + f"  cut: {{type: split, {wiring}, into: {{old: 0.8, new: 0.2}}, order: x}}\n")
    old, new = (lab.frame(name).collect()["x"] for name in ("old", "new"))
    assert old.max() < new.min()  # type: ignore[operator]
    assert (len(old), len(new)) == (320, 80)


@pytest.mark.parametrize(
    ("flow", "message"),
    [
        (tree("target: ok, features: [x], metric: rocauc"), "There is no metric rocauc. Did you mean roc_auc?"),
        (tree("target: ok, features: [x], metric: profit"), "There is no metric profit"),
        (
            tree("target: ok, features: [x]")
            + "  test: {type: evaluate, inputs: {model: m, data: lab}, outputs: {evaluation: e}, "
            "metrics: ['steps.metrics:profit'], profit: {true_positive: 1}}\n",
            "gives a metric with the same name as this function",
        ),
        (tree("target: ok, features: [x], metric: 'steps.metrics:nope'"), "steps.metrics has no function nope"),
        (tree("target: ok, features: [x], metric: 'steps.metrics:untyped'"), "untyped needs type hints to measure"),
        (tree("target: ok, features: [x], interval: 0.9"), "Only a regression has an interval"),
        (tree("target: y, features: [x], calibrate: sigmoid", "Regressor"), "Only a classifier has probabilities"),
        (tree("target: y, features: [x], balance: smote", "Regressor"), "Only a classifier has classes to balance"),
        (tree("target: ok, features: [x], weight: w"), "Column w not found"),
        (tree("target: ok, features: [x], weight: g"), "g is String and no number"),
        (tree("target: ok, features: [x], monotonic: {y: increasing}"), "y is no feature of the model"),
        (tree("target: ok, features: [g], monotonic: {g: increasing}"), "g is read as category, and only a number"),
        (tree("target: ok, features: [x], validation: {folds: 3, order: day}"), "Column day not found"),
        (tree("target: ok, features: [x], validation: {folds: 3, order: x, by: [g]}"), "Give one of by or order"),
        (
            tree("target: ok, features: [x], balance: weights").replace(TREE, "neighbors.KNeighborsClassifier"),
            "KNeighborsClassifier counts every row the same and takes no weights",
        ),
        (
            tree("target: ok, features: [x], monotonic: {x: increasing}").replace(TREE, "naive_bayes.GaussianNB"),
            "GaussianNB cannot keep a feature monotonic",
        ),
        (
            tree("target: ok, features: [x], tune: {trials: 3}").replace(TREE, "naive_bayes.GaussianNB"),
            "There are no usual values for GaussianNB",
        ),
        (tree("target: ok").replace("sklearn.tree", "nowhere.tree"), "Add it with `uv add nowhere`"),
        (auto("task: regression"), "ok is Boolean. Set `task: classification`"),
        (auto("algorithms: [knn], balance: weights"), "KNeighborsClassifier counts every row the same"),
        (auto("tune: {space: {C: {int: [1, 2]}}}"), "Each algorithm has a space of its own here"),
        (auto("algorithms: [magic]"), "'neural_net' or 'baseline'"),
    ],
)  # fmt: skip
def test_static_check(lab: Folder, flow: str, message: str) -> None:
    lab.write("steps/metrics.py", METRICS)
    lab.write("flows/main.yaml", LAB + flow)
    assert message in lab.check().diagnostics[0].message


@pytest.mark.parametrize("fields", ["target: ok, weight: w", "target: ok, features: [x], weight: w"])
def test_a_weight_that_is_not_there_is_shown_where_it_is_named(lab: Folder, fields: str) -> None:
    lab.write("flows/main.yaml", LAB + tree(fields))
    [found] = lab.check().diagnostics
    assert (found.field, found.message.split(".")[0]) == ("weight", "Column w not found")


def test_an_algorithm_that_is_not_installed(lab: Folder, monkeypatch: pytest.MonkeyPatch) -> None:
    # An entry of None makes Python say that there is no such module.
    monkeypatch.setitem(sys.modules, "xgboost", None)
    monkeypatch.setattr(train_auto, "find_spec", lambda package: None if package == "xgboost" else package)
    lab.write("flows/main.yaml", LAB + auto("algorithms: [xgboost]"))
    [found] = lab.check().diagnostics
    assert found.field == "algorithms"
    assert "Cannot import the estimator xgboost.XGBClassifier" in found.message
    lab.write("flows/main.yaml", LAB + auto("preset: best"))
    assert lab.check().diagnostics == []
    chosen = lab.project().transforms["fit"].chosen()  # type: ignore[attr-defined]
    assert "xgboost" not in [item.name for item in chosen]
