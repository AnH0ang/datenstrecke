"""Training an estimator, and the settings that every way of training shares."""

import polars as pl
import pytest

from datenstrecke.errors import StepError
from datenstrecke.learning.fitting import recipe_fit
from datenstrecke.learning.judge import Judge
from datenstrecke.learning.model import Model, ModelManifest
from datenstrecke.learning.recipe import Member, Recipe
from datenstrecke.tracking import Tracker
from datenstrecke.training.train import Train
from tests.conftest import LAB, LAB_ROWS, SCORE, Folder, train
from tests.training.conftest import Learn

TREE = "type: train, estimator: sklearn.tree.DecisionTreeClassifier"
NUMBER = "type: train, estimator: sklearn.tree.DecisionTreeRegressor"


def test_a_search_logs_its_trials(learn: Learn, tracker: Tracker) -> None:
    space = "{max_depth: {int: [1, 4]}, min_impurity_decrease: {float: [0.0001, 0.01], log: true}, "
    space += "criterion: {choice: [gini, entropy]}}"
    found = learn(
        f"{TREE}, target: ok, exclude: [y, level], validation: {{folds: 3}}, tune: {{trials: 4, space: {space}}}"
    )
    assert set(found["model"]["params"]) == {"max_depth", "min_impurity_decrease", "criterion"}
    assert len(found["report"]["trials"]) == 4
    parent = f"tags.mlflow.parentRunId = '{found['model']['run_id']}'"
    assert len(tracker.connect().search_runs(experiment_names=["m"], filter_string=parent)) == 4


def test_what_a_prediction_adds(learn: Learn, tracker: Tracker) -> None:
    def added(fields: str) -> dict[str, pl.DataType]:
        found = learn(f"{fields}, features: [x, g]")
        model = tracker.model_load(ModelManifest.model_validate(found["model"]), found["metrics"])
        schema = model.predict(LAB_ROWS).schema
        assert {name: str(dtype) for name, dtype in schema.items() if name not in LAB_ROWS.columns} == (
            found["model"]["added"]
        )
        return {name: dtype for name, dtype in schema.items() if name not in LAB_ROWS.columns}

    number = pl.Float64()
    assert added(f"{NUMBER}, target: y") == {"prediction": number}
    assert added(f"{TREE}, target: ok") == {"prediction": pl.Boolean(), "probability": number}
    names = ["probability_high", "probability_low", "probability_mid"]
    assert added(f"{TREE}, target: level") == {"prediction": pl.String(), **dict.fromkeys(names, number)}


def test_a_dataset_on_the_input_validation_measures_the_model(lab: Folder) -> None:
    manifest = train(lab, """\
  cut:
    type: split
    inputs: {data: lab}
    outputs: {a: learn, b: held}
    into: {a: 0.7, b: 0.3}

  fit:
    type: train
    inputs: {data: learn, validation: held}
    outputs: {model: m}
    target: ok
    exclude: [y, level]
    estimator: sklearn.tree.DecisionTreeClassifier
""")  # fmt: skip
    assert manifest["model"]["trained_on"].startswith("learn@")
    assert manifest["metrics"]["accuracy"] > 0.9
    lab.replace("flows/main.yaml", "    estimator:", "    validation: {folds: 3}\n    estimator:")
    assert "already measures the model" in lab.problems()[0][1]


def test_a_search_without_a_space_takes_the_usual_one(learn: Learn) -> None:
    model = learn(f"{TREE}, target: ok, features: [x], params: {{max_depth: 3}}, tune: {{trials: 2}}")["model"]
    assert set(model["params"]) == {"max_depth", "min_samples_leaf"}
    assert model["params"]["max_depth"] == 3


def test_folds_and_classes_are_kept(learn: Learn) -> None:
    found = learn(f"{TREE}, target: ok, features: [x], validation: {{folds: 4, by: [g, x]}}")
    folds = [fold["accuracy"] for fold in found["report"]["folds"]]
    assert len(folds) == 4
    assert found["metrics"]["accuracy"] == pytest.approx(sum(folds) / 4)
    assert [(item["label"], item["rows"]) for item in found["report"]["classes"]] == [("False", 210), ("True", 190)]


def test_columns_with_a_task_of_their_own_are_no_features() -> None:
    settings = {"estimator": "sklearn.tree.DecisionTreeClassifier", "target": "ok", "outputs": {}}
    dividing = {"weight": "y", "validation": {"holdout": 0.3, "order": "x"}}
    assert Train.model_validate({**settings, **dividing, "exclude": ["level"]}).features_of(LAB_ROWS.schema) == ["g"]
    named = Train.model_validate({**settings, **dividing, "features": ["x", "g"]})
    assert named.features_of(LAB_ROWS.schema) == ["x", "g"]


def test_calibrated_probabilities(learn: Learn) -> None:
    before = learn(f"{TREE}, target: ok, features: [g]")["metrics"]["brier"]
    found = learn(f"{TREE}, target: ok, features: [g], calibrate: isotonic, balance: smote")
    assert found["metrics"]["brier"] == pytest.approx(before, abs=0.03)
    assert found["report"]["importance"]


def test_a_version_records_what_a_form_shows_for_its_features(learn: Learn) -> None:
    rows = LAB_ROWS.with_columns(n=pl.col("x").cast(pl.Int32), empty=pl.lit(None, dtype=pl.Float64))
    found = learn(f"{TREE}, target: ok, features: [x, n, g, empty]", rows)["model"]
    inputs = {item["name"]: item for item in found["inputs"]}
    assert (inputs["x"]["typical"], inputs["x"]["min"], inputs["x"]["max"]) == (20, 0, 39)
    assert (inputs["n"]["type"], inputs["n"]["typical"]) == ("Int32", 20)
    assert (inputs["g"]["typical"], sorted(inputs["g"]["choices"])) == ("a", ["a", "b", "c"])
    assert inputs["empty"]["typical"] is None


def test_an_interval_around_predictions(lab: Folder) -> None:
    fields = "target: y, features: [x], interval: 0.9, params: {max_depth: 3}, validation: {folds: 4}"
    wired = "inputs: {data: lab}, outputs: {model: m}"
    fit = f"  fit: {{{NUMBER}, {wired}, {fields}}}\n"
    measure = "  test: {type: evaluate, inputs: {model: m, data: lab}, outputs: {evaluation: e}, explain: false}\n"
    lab.write("flows/main.yaml", LAB + fit + SCORE + measure)
    # The columns are known before the first model.
    assert list(lab.check()["schemas"]["p"])[-3:] == ["prediction", "prediction_low", "prediction_high"]
    assert set(lab.statuses("p", "e").values()) == {"built", "inlined"}
    rows = lab.frame("p")
    assert (rows["prediction_low"] <= rows["prediction"]).all()
    assert (rows["prediction"] <= rows["prediction_high"]).all()
    measured = dict(lab.frame("e").iter_rows())
    # The model has seen these rows, so it can only be closer than it promises.
    assert 0.9 <= measured["interval_coverage"] <= 1
    assert 0 < measured["interval_width"] < 40


def test_a_learning_curve_leaves_out_parts_that_are_too_small() -> None:
    rows = pl.DataFrame({"x": [float(i % 7) for i in range(200)], "ok": [i % 7 > 3 for i in range(200)]})
    tree = "sklearn.tree.DecisionTreeClassifier"
    transform = Train.model_validate({"outputs": {"model": "m"}, "target": "ok", "estimator": tree})

    def fit(learned: pl.DataFrame) -> Model:
        if learned.height < 60:
            raise ValueError("too few rows for five folds")
        recipe = Recipe(target="ok", features=["x"], members=[Member(name="one", estimator=tree)])
        return Model(recipe_fit(recipe, learned, "classification"), ["x"], "ok")

    found = transform.stages(fit, Judge("roc_auc"), (rows[:160], rows[160:]))
    assert [stage.rows for stage in found] == [80, 120, 160]


def test_rows_without_a_label_are_left_out(learn: Learn) -> None:
    some = LAB_ROWS.with_columns(ok=pl.when(pl.col("g") != "c").then("ok"))
    found = learn(f"{TREE}, target: ok, features: [x], validation: {{folds: 2}}", some)
    assert sum(item["rows"] for item in found["report"]["classes"]) == some["ok"].count()
    with pytest.raises(StepError, match="No row has a value in ok"):
        learn(f"{TREE}, target: ok, features: [x]", LAB_ROWS.with_columns(ok=pl.lit(None, dtype=pl.Boolean)))


def test_a_loaded_model_is_the_one_that_was_logged(learn: Learn, tracker: Tracker) -> None:
    found = learn(f"{NUMBER}, target: y, features: [x], interval: 0.8")
    model = tracker.model_load(ModelManifest.model_validate(found["model"]), found["metrics"])
    assert (model.features, model.target, model.metrics) == (["x"], "y", found["metrics"])
    assert model.predict(LAB_ROWS).columns[-3:] == ["prediction", "prediction_low", "prediction_high"]
    with pytest.raises(StepError, match="The model needs the columns x"):
        model.predict(LAB_ROWS.drop("x"))
