"""Models that a function of the project fits or returns."""

import json
from pathlib import Path

import polars as pl
import pytest

from datenstrecke.errors import StepError
from tests.conftest import LAB, LAB_ROWS, SCORE, Folder, train
from tests.training.conftest import Checked, Learn
from tests.training.functions import MODELS, WITNESS


def written(root: Path, name: str, text: str) -> None:
    (root / "steps").mkdir(exist_ok=True)
    (root / "steps" / name).write_text(text)


def custom(function: str, fields: str) -> str:
    return f"type: train_python, function: 'steps.models:{function}', features: [x], {fields}"


def flow(function: str, fields: str) -> str:
    return f"  fit: {{{custom(function, fields)}, inputs: {{data: lab}}, outputs: {{model: m}}}}\n"


def test_a_function_of_a_python_transform_may_return_a_model(lab: Folder) -> None:
    lab.write("steps/fit.py", """\
import polars as pl
from sklearn.dummy import DummyClassifier

from datenstrecke import Model


def fit(lab: pl.DataFrame, *, strategy: str = "prior") -> Model:
    fitted = DummyClassifier(strategy=strategy).fit(lab.select("x").to_numpy(), lab["ok"].to_numpy())
    return Model(estimator=fitted, features=["x"], target="ok", metrics={"accuracy": 0.5})
""")  # fmt: skip
    fit = "  fit: {type: python, function: 'steps.fit:fit', inputs: {lab: lab}, outputs: {model: m}}\n"
    manifest = train(lab, fit)
    assert (manifest["kind"], manifest["metrics"]) == ("model", {"accuracy": 0.5})
    assert lab.model("m").predict(LAB_ROWS).columns[-2:] == ["prediction", "probability"]


def test_a_function_trains_a_measured_model(lab: Folder) -> None:
    lab.write("steps/models.py", MODELS)
    body = flow("threshold", "target: ok, params: {at: 20}, validation: {folds: 4}") + SCORE
    manifest = train(lab, body, "p")
    assert (manifest["metrics"]["accuracy"], manifest["model"]["params"]) == (1.0, {"at": 20})
    assert manifest["model"]["trained_on"].startswith("lab@")
    # The class of the project goes along with the model, because scoring does not import its code.
    rows = lab.frame("p")
    assert rows["prediction"].to_list() == rows["ok"].to_list()
    lab.replace("steps/models.py", "> self.at", ">= self.at")
    assert lab.reasons("m")["fit"] == ("build", "code changed")
    # A new version is a decision, as for a train transform.
    assert lab.reasons()["fit"][0] == "keep"


def test_a_search_gives_a_function_its_parameters(learn: Learn, tmp_path: Path) -> None:
    written(tmp_path, "models.py", MODELS)
    space = "tune: {trials: 6, space: {at: {choice: [0, 20, 35]}}}"
    assert learn(custom("threshold", f"target: ok, metric: accuracy, {space}"))["model"]["params"] == {"at": 20}


@pytest.mark.parametrize(
    ("validation", "measured"),
    [("validation: {holdout: 0.25}", 75), ("validation: {folds: 3}", 100), ("", 50)],
    ids=["holdout", "folds", "dataset"],
)
def test_a_search_never_sees_the_rows_that_give_the_metrics(
    learn: Learn, tmp_path: Path, validation: str, measured: int
) -> None:
    written(tmp_path, "witness.py", WITNESS)
    rows = pl.DataFrame({"x": range(350)}).with_columns(ok=pl.col("x") % 2 == 0)
    others = {} if validation else {"validation": rows.tail(50)}
    fields = "type: train_python, target: ok, function: 'steps.witness:watch', metric: accuracy"
    learn(f"{fields}, tune: {{trials: 4, space: {{at: {{int: [1, 9]}}}}}}, {validation}", rows.head(300), **others)
    seen = [json.loads(line) for line in (tmp_path / "seen.jsonl").read_text().splitlines()]
    # The version that is kept learns from every row. Before it comes the search, and after it the metrics.
    kept = next(place for place, (does, xs) in enumerate(seen) if does == "fit" and len(xs) == 300)
    searched = {x for _, xs in seen[:kept] for x in xs}
    predicted = [set(xs) for does, xs in seen[kept + 1 :] if does == "predict"]
    assert len(predicted[0]) == measured
    assert not searched & predicted[0]
    # A warning compares them with the rows that the measured model learned from.
    assert all(rows == predicted[0] or not rows & predicted[0] for rows in predicted)


def test_a_function_fits_a_regression(learn: Learn, tmp_path: Path) -> None:
    written(tmp_path, "models.py", MODELS)
    found = learn(custom("ridge", "target: y, task: regression"))
    assert (found["model"]["metric"], found["metrics"]["r2"] > 0.95) == ("rmse", True)


def test_a_pipeline_that_does_not_name_its_columns_has_no_importance(learn: Learn, tmp_path: Path) -> None:
    written(tmp_path, "models.py", MODELS)
    assert learn(custom("doubled", "target: ok"))["report"]["importance"] == []


@pytest.mark.parametrize(
    ("function", "fields", "message"),
    [
        ("ridge", "target: y", "steps.models:ridge fits a model for regression. Set `task: regression`"),
        ("unfitted", "target: ok", "steps.models:unfitted must return a fitted estimator, not NoneType"),
    ],
)
def test_what_a_training_function_must_return(
    learn: Learn, tmp_path: Path, function: str, fields: str, message: str
) -> None:
    written(tmp_path, "models.py", MODELS)
    with pytest.raises(StepError) as caught:
        learn(custom(function, fields))
    assert str(caught.value) == message


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        (custom("threshold", "target: ok"), "steps.models:threshold needs the parameter at"),
        (custom("threshold", "target: ok, params: {at: 1, to: 2}"), "steps.models:threshold has no argument to"),
        (custom("nope", "target: ok"), "steps.models has no function nope"),
        (custom("untyped", "target: ok"), "steps.models:untyped needs type hints to train a model"),
        (custom("plain", "target: ok"), "steps.models:plain needs type hints to train a model"),
    ],
)
def test_the_check_of_a_training_function(checked: Checked, tmp_path: Path, fields: str, message: str) -> None:
    written(tmp_path, "models.py", MODELS)
    assert message in checked(fields)[1]


def test_a_training_function_is_no_step(lab: Folder) -> None:
    lab.write("steps/models.py", MODELS)
    fit = "  fit: {type: python, function: 'steps.models:ridge', inputs: {rows: lab}, outputs: {model: m}}\n"
    lab.write("flows/main.yaml", LAB + fit)
    message = "steps.models:ridge fits an estimator. Run it with a train_python transform"
    assert message in lab.problems()[0][1]


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (flow("threshold", "target: okk"), "Column okk not found. Did you mean ok?"),
        (flow("ridge", "target: y"), "y is Float64. Set `task: regression`"),
        (flow("ridge", "target: ok, task: regression"), "ok is Boolean. Set `task: classification`"),
    ],
)
def test_the_label_fits_the_task(lab: Folder, body: str, message: str) -> None:
    lab.write("steps/models.py", MODELS)
    lab.write("flows/main.yaml", LAB + body)
    assert message in lab.problems()[0][1]
