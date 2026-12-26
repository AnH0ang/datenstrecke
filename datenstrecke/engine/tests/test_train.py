"""Training beyond the example: search, folds, regression, several classes and models from Python steps."""

import polars as pl
import pytest

from datenstrecke.engine.check import project_check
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


def train(lab: Folder, body: str) -> Manifest:
    lab.write("flows/main.yaml", "nodes:\n  lab: {type: source, connection: files, path: lab.parquet}\n" + body)
    assert project_check(lab.project(), lab.context()).diagnostics == []
    assert set(lab.build(["m"]).values()) <= {"built", "inlined"}
    manifest = lab.local().store().manifest_get("m", lab.local().current()["m"])
    assert manifest
    assert manifest.model
    return manifest


def test_search_logs_trials(lab: Folder) -> None:
    manifest = train(lab, """\
  m:
    type: train
    input: lab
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
  m: {type: train, input: lab, target: y, exclude: [ok, level], estimator: sklearn.linear_model.LinearRegression}
  p: {type: predict, model: m, input: lab}
""")  # fmt: skip
    assert manifest.metrics["r2"] > 0.95
    assert lab.build(["p"])["p"] == "built"
    schema = lab.workspace(lab.plan(["p"])).frames("p")[""].collect_schema()
    assert schema["prediction"] == pl.Float64
    assert "probability" not in schema


def test_several_classes(lab: Folder) -> None:
    train(lab, """\
  m: {type: train, input: lab, target: level, features: [x, g], estimator: sklearn.tree.DecisionTreeClassifier}
  p: {type: predict, model: m, input: lab}
""")  # fmt: skip
    lab.build(["p"])
    names = lab.workspace(lab.plan(["p"])).frames("p")[""].collect_schema().names()
    assert names[-4:] == ["prediction", "probability_high", "probability_low", "probability_mid"]


def test_a_python_step_may_return_a_model(lab: Folder) -> None:
    lab.write("steps/fit.py", """\
import polars as pl
from sklearn.dummy import DummyClassifier

from datenstrecke import Model


def fit(lab: pl.DataFrame, *, strategy: str = "prior") -> Model:
    fitted = DummyClassifier(strategy=strategy).fit(lab.select("x").to_numpy(), lab["ok"].to_numpy())
    return Model(estimator=fitted, features=["x"], target="ok", metrics={"accuracy": 0.5})
""")  # fmt: skip
    manifest = train(lab, "  m: {type: python, function: 'steps.fit:fit', inputs: {lab: lab}}\n"
                     "  p: {type: predict, model: m, input: lab}\n")  # fmt: skip
    assert manifest.metrics == {"accuracy": 0.5}
    assert lab.build(["p"])["p"] == "built"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ("target: okk, exclude: [y]", "Column okk not found. Did you mean ok?"),
        ("target: ok, params: {max_dept: 3}", "has no parameter max_dept. Did you mean max_depth?"),
        ("target: ok, estimator: sklearn.tree.Nope", "Cannot import the estimator sklearn.tree.Nope"),
    ],
)
def test_static_check_of_a_train_node(lab: Folder, change: str, message: str) -> None:
    estimator = "" if "estimator" in change else ", estimator: sklearn.tree.DecisionTreeClassifier"
    lab.write("flows/main.yaml", "nodes:\n  lab: {type: source, connection: files, path: lab.parquet}\n"
              f"  m: {{type: train, input: lab, {change}{estimator}}}\n")  # fmt: skip
    assert message in project_check(lab.project(), lab.context()).diagnostics[0].message
