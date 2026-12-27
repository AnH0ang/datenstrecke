"""Training beyond the example: search, folds, regression, several classes and models from Python code."""

import json
import sys

import polars as pl
import pytest
from sklearn.linear_model import LogisticRegression

from datenstrecke.engine.executor import plan_run
from datenstrecke.engine.learning.features import features_lost
from datenstrecke.engine.learning.fitting import model_fit
from datenstrecke.engine.steps.loading import ENTERED, modules_forget
from datenstrecke.engine.store import Manifest
from datenstrecke.engine.tests.conftest import Folder


@pytest.fixture
def lab(shop: Folder) -> Folder:
    rows = 400
    pl.DataFrame(
        {
            "x": [float(i % 40) for i in range(rows)],
            "g": [("a", "b", "c")[i % 3] for i in range(rows)],
            "ok": [(i % 40) > 20 for i in range(rows)],
            "level": [("low", "mid", "high")[min((i % 40) // 14, 2)] for i in range(rows)],
            "y": [2.0 * (i % 40) + (i % 3) for i in range(rows)],
        }
    ).write_parquet(shop.root / "data/lab.parquet")
    return shop


LAB = "datasets:\n  lab: {connection: files, path: lab.parquet}\ntransforms:\n"
SCORE = "  score: {type: predict, inputs: {model: m, data: lab}, outputs: {data: p}}\n"


def train(lab: Folder, body: str) -> Manifest:
    lab.write("flows/main.yaml", LAB + body)
    assert lab.check().diagnostics == []
    assert set(lab.build(["m"]).values()) <= {"built", "inlined"}
    manifest = lab.local().store().manifest_get("m", lab.local().current()["m"])
    assert manifest
    assert manifest.model
    return manifest


def test_search_logs_trials(lab: Folder) -> None:
    manifest = train(lab, """\
  fit:
    type: train
    inputs: {data: lab}
    outputs: {model: m}
    target: ok
    exclude: [y, level]
    estimator: sklearn.tree.DecisionTreeClassifier
    validation: {folds: 3}
    tune:
      trials: 4
      space:
        max_depth: {int: [1, 4]}
        min_impurity_decrease: {float: [0.0001, 0.01], log: true}
        criterion: {choice: [gini, entropy]}
""")  # fmt: skip
    assert manifest.model
    assert set(manifest.model.params) == {"max_depth", "min_impurity_decrease", "criterion"}
    mlflow = lab.local().tracker().connect()
    children = mlflow.search_runs(
        experiment_names=["m"], filter_string=f"tags.mlflow.parentRunId = '{manifest.model.run_id}'"
    )
    assert len(children) == 4


def test_regression_and_prediction(lab: Folder) -> None:
    manifest = train(lab, """\
  fit:
    type: train
    inputs: {data: lab}
    outputs: {model: m}
    target: y
    exclude: [ok, level]
    estimator: sklearn.linear_model.LinearRegression
""" + SCORE)  # fmt: skip
    assert manifest.metrics["r2"] > 0.95
    assert lab.build(["p"])["score"] == "built"
    schema = lab.frame("p").collect_schema()
    assert schema["prediction"] == pl.Float64
    assert "probability" not in schema


def test_several_classes(lab: Folder) -> None:
    train(lab, """\
  fit:
    type: train
    inputs: {data: lab}
    outputs: {model: m}
    target: level
    features: [x, g]
    estimator: sklearn.tree.DecisionTreeClassifier
""" + SCORE)  # fmt: skip
    lab.build(["p"])
    names = lab.frame("p").collect_schema().names()
    assert names[-4:] == ["prediction", "probability_high", "probability_low", "probability_mid"]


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
    assert manifest.model
    assert manifest.model.trained_on.startswith("learn@")
    assert manifest.metrics["accuracy"] > 0.9
    lab.replace("flows/main.yaml", "    estimator:", "    validation: {folds: 3}\n    estimator:")
    assert "already measures the model" in lab.project().diagnostics[0].message


def test_a_python_function_may_return_a_model(lab: Folder) -> None:
    lab.write("steps/fit.py", """\
import polars as pl
from sklearn.dummy import DummyClassifier

from datenstrecke import Model


def fit(lab: pl.DataFrame, *, strategy: str = "prior") -> Model:
    fitted = DummyClassifier(strategy=strategy).fit(lab.select("x").to_numpy(), lab["ok"].to_numpy())
    return Model(estimator=fitted, features=["x"], target="ok", metrics={"accuracy": 0.5})
""")  # fmt: skip
    fit = "  fit: {type: python, function: 'steps.fit:fit', inputs: {lab: lab}, outputs: {model: m}}\n"
    manifest = train(lab, fit + SCORE)
    assert lab.project().kinds["m"] == "model"
    assert (manifest.kind, manifest.metrics) == ("model", {"accuracy": 0.5})
    assert lab.build(["p"])["score"] == "built"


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
    model = model_fit(LogisticRegression(), rows, "ok", ["note", "plan", "x"], {})
    names = model.estimator[:-1].get_feature_names_out().tolist()
    assert names == ["x", "note_infrequent_sklearn", "plan_basic", "plan_free", "plan_pro"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ("target: okk, exclude: [y]", "Column okk not found. Did you mean ok?"),
        ("target: ok, params: {max_dept: 3}", "has no parameter max_dept. Did you mean max_depth?"),
        ("target: ok, estimator: sklearn.tree.Nope", "Cannot import the estimator sklearn.tree.Nope"),
    ],
)
def test_static_check_of_a_train_transform(lab: Folder, change: str, message: str) -> None:
    estimator = "" if "estimator" in change else ", estimator: sklearn.tree.DecisionTreeClassifier"
    wiring = "inputs: {data: lab}, outputs: {model: m}"
    lab.write("flows/main.yaml", LAB + f"  fit: {{type: train, {wiring}, {change}{estimator}}}\n")
    assert message in lab.check().diagnostics[0].message


MODELS = """\
import numpy as np
import polars as pl
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer


class Threshold(ClassifierMixin, BaseEstimator):
    def __init__(self, at: float = 0) -> None:
        self.at = at

    def fit(self, rows, labels):
        self.classes_ = np.unique(np.asarray(labels))
        return self

    def predict(self, rows):
        return self.classes_[(np.asarray(rows)[:, 0] > self.at).astype(int)]


def threshold(rows: pl.DataFrame, labels: pl.Series, *, at: float) -> BaseEstimator:
    \"\"\"True above a value.\"\"\"
    assert rows.columns == ["x"]
    return Threshold(at).fit(rows, labels)


def ridge(rows: pl.DataFrame, labels: pl.Series) -> BaseEstimator:
    return Ridge().fit(rows, labels)


def doubled(rows: pl.DataFrame, labels: pl.Series) -> BaseEstimator:
    return make_pipeline(FunctionTransformer(twice), LogisticRegression()).fit(rows, labels)


def twice(rows):
    return rows * 2


def unfitted(rows: pl.DataFrame, labels: pl.Series) -> BaseEstimator:
    return None


def untyped(rows, labels):
    return Ridge().fit(rows, labels)


def plain(lab: pl.LazyFrame) -> pl.LazyFrame:
    return lab
"""


def custom(function: str, fields: str) -> str:
    wiring = "inputs: {data: lab}, outputs: {model: m}"
    return f"  fit: {{type: train_python, function: 'steps.models:{function}', {wiring}, features: [x], {fields}}}\n"


def test_a_python_function_trains_a_measured_model(lab: Folder) -> None:
    lab.write("steps/models.py", MODELS)
    fit = custom("threshold", "target: ok, params: {at: 20}, validation: {folds: 4}")
    lab.write("flows/main.yaml", LAB + fit + SCORE)
    assert lab.check().schemas["p"]["probability"] == "Float64"
    manifest = train(lab, fit + SCORE)
    assert manifest.model
    assert (manifest.metrics["accuracy"], manifest.model.params) == (1.0, {"at": 20})
    assert manifest.model.trained_on.startswith("lab@")
    lab.replace("steps/models.py", "> self.at", ">= self.at")
    assert lab.plan(["m"]).step("fit").reason == "code changed"
    # A new version is a decision, as for a train transform.
    assert lab.actions()["fit"] == "keep"


def test_a_model_brings_the_classes_of_the_project_along(lab: Folder) -> None:
    lab.write("steps/models.py", MODELS)
    train(lab, custom("threshold", "target: ok, params: {at: 20}") + SCORE)
    # On the server every step runs in a process of its own, and scoring does not import the code.
    modules_forget(lab.root)
    sys.path.remove(str(lab.root))
    ENTERED.clear()
    assert lab.build(["p"])["score"] == "built"
    rows = lab.frame("p").collect()
    assert rows["prediction"].to_list() == rows["ok"].to_list()


def test_a_search_gives_a_function_its_parameters(lab: Folder) -> None:
    lab.write("steps/models.py", MODELS)
    space = "tune: {trials: 6, space: {at: {choice: [0, 20, 35]}}}"
    manifest = train(lab, custom("threshold", f"target: ok, metric: accuracy, {space}"))
    assert manifest.model
    assert manifest.model.params == {"at": 20}


WITNESS = """\
import json
from pathlib import Path

import numpy as np
import polars as pl
from sklearn.base import BaseEstimator, ClassifierMixin

SEEN = Path(__file__).parents[1] / "seen.jsonl"


class Witness(ClassifierMixin, BaseEstimator):
    def __init__(self, at: int = 0) -> None:
        self.at = at

    def note(self, does, rows):
        with SEEN.open("a") as file:
            file.write(json.dumps([does, rows["x"].to_list()]) + "\\n")

    def fit(self, rows, labels):
        self.note("fit", rows)
        self.classes_ = np.unique(labels.to_numpy())
        return self

    def predict(self, rows):
        self.note("predict", rows)
        return self.classes_[(rows["x"].to_numpy() % 10 > self.at).astype(int)]


def watch(rows: pl.DataFrame, labels: pl.Series, *, at: int) -> BaseEstimator:
    return Witness(at).fit(rows, labels)
"""


@pytest.mark.parametrize(
    ("inputs", "validation", "measured"),
    [
        ("{data: lab}", "validation: {holdout: 0.25}", 75),
        ("{data: lab}", "validation: {folds: 3}", 100),
        ("{data: lab, validation: later}", "", 50),
    ],
    ids=["holdout", "folds", "dataset"],
)
def test_a_search_never_sees_the_rows_that_give_the_metrics(
    lab: Folder, inputs: str, validation: str, measured: int
) -> None:
    lab.write("steps/witness.py", WITNESS)
    rows = pl.DataFrame({"x": range(350)}).with_columns(ok=pl.col("x") % 2 == 0)
    rows.head(300).write_parquet(lab.root / "data/lab.parquet")
    rows.tail(50).write_parquet(lab.root / "data/later.parquet")
    lab.write("flows/later.yaml", "datasets:\n  later: {connection: files, path: later.parquet}\n")
    train(lab, f"""\
  fit:
    type: train_python
    inputs: {inputs}
    outputs: {{model: m}}
    target: ok
    function: steps.witness:watch
    metric: accuracy
    tune: {{trials: 4, space: {{at: {{int: [1, 9]}}}}}}
    {validation}
""")  # fmt: skip
    seen = [json.loads(line) for line in (lab.root / "seen.jsonl").read_text().splitlines()]
    # The version that is kept learns from every row. Before it comes the search, and after it the metrics.
    kept = next(place for place, (does, xs) in enumerate(seen) if does == "fit" and len(xs) == 300)
    searched = {x for _, xs in seen[:kept] for x in xs}
    predicted = [set(xs) for does, xs in seen[kept + 1 :] if does == "predict"]
    assert len(predicted[0]) == measured
    assert not searched & predicted[0]
    # A warning compares them with the rows that the measured model learned from.
    assert all(rows == predicted[0] or not rows & predicted[0] for rows in predicted)


def test_a_function_fits_a_regression(lab: Folder) -> None:
    lab.write("steps/models.py", MODELS)
    manifest = train(lab, custom("ridge", "target: y, task: regression"))
    assert manifest.model
    assert (manifest.model.metric, manifest.metrics["r2"] > 0.95) == ("rmse", True)


def test_a_pipeline_that_does_not_name_its_columns_has_no_importance(lab: Folder) -> None:
    lab.write("steps/models.py", MODELS)
    manifest = train(lab, custom("doubled", "target: ok"))
    assert manifest.report
    assert manifest.report.importance == []


@pytest.mark.parametrize(
    ("function", "fields", "message"),
    [
        ("ridge", "target: y", "steps.models:ridge fits a model for regression. Set `task: regression`"),
        ("unfitted", "target: ok", "steps.models:unfitted must return a fitted estimator, not NoneType"),
    ],
)
def test_what_a_training_function_must_return(lab: Folder, function: str, fields: str, message: str) -> None:
    lab.write("steps/models.py", MODELS)
    lab.write("flows/main.yaml", LAB + custom(function, fields))
    plan, workspace = lab.plan(["m"]), lab.workspace()
    results = plan_run(workspace, plan, publish=lab.local().publish)
    assert (results[-1].status, results[-1].error) == ("failed", message)


@pytest.mark.parametrize(
    ("flow", "message"),
    [
        (custom("threshold", "target: okk"), "Column okk not found. Did you mean ok?"),
        (custom("threshold", "target: ok"), "steps.models:threshold needs the parameter at"),
        (custom("threshold", "target: ok, params: {at: 1, to: 2}"), "steps.models:threshold has no argument to"),
        (custom("ridge", "target: y"), "y is Float64. Set `task: regression`"),
        (custom("ridge", "target: ok, task: regression"), "ok is Boolean. Set `task: classification`"),
        (custom("nope", "target: ok"), "steps.models has no function nope"),
        (custom("untyped", "target: ok"), "steps.models:untyped needs type hints to train a model"),
        (custom("plain", "target: ok"), "steps.models:plain needs type hints to train a model"),
        (
            "  fit: {type: python, function: 'steps.models:ridge', inputs: {rows: lab}, outputs: {model: m}}\n",
            "steps.models:ridge fits an estimator. Run it with a train_python transform",
        ),
    ],
)
def test_static_check_of_a_training_function(lab: Folder, flow: str, message: str) -> None:
    lab.write("steps/models.py", MODELS)
    lab.write("flows/main.yaml", LAB + flow)
    assert message in lab.check().diagnostics[0].message
