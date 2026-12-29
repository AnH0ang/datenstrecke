"""Measuring a model on labelled rows, with everything that can be asked for."""

import shutil
from pathlib import Path

import polars as pl
import pytest

from datenstrecke.errors import StepError
from tests.conftest import LAB_ROWS, MANIFEST, Folder
from tests.learning.samples import CUSTOMERS
from tests.training.conftest import Learn
from tests.training.functions import METRICS

TREE = "type: train, estimator: sklearn.tree.DecisionTreeClassifier"
FLOW = """\
datasets:
  people: {connection: files, path: people.parquet}
transforms:
  fit:
    type: train
    inputs: {data: people}
    outputs: {model: m}
    target: leaves
    features: [spend, age, plan, noise]
    estimator: sklearn.linear_model.LogisticRegression
    learning_curve: true
  judge:
    type: evaluate
    inputs: {model: m, data: people}
    outputs: {evaluation: e}
    threshold: 0.7
    profit: {true_positive: 5, false_positive: -1}
    groups: [level]
    fairness: {columns: [plan]}
    metrics: ['steps.metrics:chosen']
  score:
    type: predict
    inputs: {model: m, data: people}
    outputs: {data: p}
    threshold: 0.7
    reasons: 2
    overrides:
      - {when: age > 70 AND probability < 0.9, prediction: true, name: old}
      - {when: plan = 'pro', prediction: false}
"""


PEOPLE = pytest.mark.xdist_group("people")


@pytest.fixture(scope="module")
def people(tmp_path_factory: pytest.TempPathFactory, mlflow_empty: Path) -> Folder:
    """The flow above, built once. Tests must not change it."""
    folder = Folder(tmp_path_factory.mktemp("people") / "shop")
    folder.write("datenstrecke.yaml", MANIFEST)
    folder.write("connections.yaml", "files: {type: local, root: data}\n")
    folder.write("steps/metrics.py", METRICS)
    folder.write("flows/main.yaml", FLOW)
    shutil.copytree(mlflow_empty, folder.root / ".datenstrecke/mlflow")
    (folder.root / "data").mkdir()
    CUSTOMERS.write_parquet(folder.root / "data/people.parquet")
    assert set(folder.statuses("fit", "judge", "score").values()) == {"built", "inlined"}
    return folder


@PEOPLE
def test_a_flow_with_every_option(people: Folder) -> None:
    model, evaluation = people.manifest("m"), people.manifest("e")
    assert [stage["rows"] for stage in model["report"]["learning"]] == [32, 80, 160, 240, 320]
    assert model["model"]["inputs"][2]["typical"] == "free"
    sample = people.model("m").sample
    assert sample is not None
    assert sample.height == 400
    assert {"profit", "parity_plan", "chosen"} <= evaluation["metrics"].keys()
    assert dict(people.frame("e").iter_rows()) == evaluation["metrics"]
    assert (evaluation["report"]["threshold"], len(evaluation["report"]["dependence"])) == (0.7, 4)


@PEOPLE
def test_a_score_has_reasons_and_follows_the_overrides(people: Folder) -> None:
    rows = people.frame("p")
    assert rows.columns[-4:] == ["prediction", "probability", "reasons", "override"]
    old = (pl.col("age") > 70) & (pl.col("probability") < 0.9)
    said = pl.when(old).then(True).when(pl.col("plan") == "pro").then(False).otherwise(pl.col("probability") >= 0.7)
    assert rows.select((pl.col("prediction") == said).all()).item()
    assert set(rows["override"]) == {"old", "plan = 'pro'", None}
    assert {len(reasons) for reasons in rows["reasons"]} == {2}


@PEOPLE
def test_an_override_says_a_class_of_the_model(people: Folder, tmp_path: Path) -> None:
    """What the classes are is known once the model has been trained."""
    shutil.copytree(people.root, tmp_path / "shop")
    changed = Folder(tmp_path / "shop")
    changed.replace("flows/main.yaml", "prediction: true, name: old", "prediction: gone, name: old")
    message = "The model never predicts gone. Its classes: false, true"
    assert changed.problems() == [("overrides.0.prediction", message)]


def test_the_check_of_the_options(shop: Folder) -> None:
    CUSTOMERS.write_parquet(shop.root / "data/people.parquet")
    shop.write("datenstrecke.yaml", f"{MANIFEST}params: {{at: {{type: float, default: 1.5}}}}\n")
    fit = FLOW.split("  judge:")[0].replace("    learning_curve: true\n", "")
    measure = "{type: evaluate, inputs: {model: m, data: people}"
    score = "{type: predict, inputs: {model: m, data: people}"
    shop.write("flows/main.yaml", f"""\
{fit}
  one: {measure}, outputs: {{evaluation: a}}, groups: [levl]}}
  two: {measure}, outputs: {{evaluation: b}}, fairness: {{columns: [pln]}}}}
  three: {score}, outputs: {{data: c}}, overrides: [{{when: agee > 70, prediction: true}}]}}
  four: {score}, outputs: {{data: d}}, threshold: '${{params.at}}'}}
""")  # fmt: skip
    found = {item["node"]: (item["field"], item["message"]) for item in shop.check()["diagnostics"]}
    assert found["one"] == ("groups", "Column levl not found. Did you mean level?")
    assert found["two"] == ("fairness.columns", "Column pln not found. Did you mean plan?")
    assert found["three"][0] == "overrides.0.when"
    assert "Did you mean age?" in found["three"][1]
    assert found["four"] == ("threshold", "${params.at} is 1.5. A threshold is between 0 and 1")


def test_a_threshold_and_a_profit_need_two_classes(learn: Learn, evaluate: Learn) -> None:
    several = learn(f"{TREE}, target: level, features: [x]")
    with pytest.raises(StepError, match="A threshold needs a model with two classes"):
        evaluate(several, "threshold: 0.7")
    with pytest.raises(StepError, match="A profit needs a model with two classes"):
        evaluate(several, "profit: {true_positive: 1}")


def test_rows_with_a_label_are_needed(learn: Learn, evaluate: Learn) -> None:
    unknown = LAB_ROWS.with_columns(ok=pl.lit(None, dtype=pl.Boolean))
    with pytest.raises(StepError, match="No row has a value in ok"):
        evaluate(learn(f"{TREE}, target: ok, features: [x]"), rows=unknown)


def test_explanations_follow_a_function_of_the_project(learn: Learn, evaluate: Learn, tmp_path: Path) -> None:
    (tmp_path / "steps").mkdir()
    (tmp_path / "steps/metrics.py").write_text(METRICS)
    found = learn(f"{TREE}, target: ok, features: [x, y], metric: 'steps.metrics:cost'")
    report = evaluate(found, "metrics: ['steps.metrics:cost'], groups: [g]")["report"]
    assert (report["metric"], report["minimized"]) == ("cost", ["log_loss", "brier", "cost"])
    # Without the feature that decides, more rows are wrong, so the cost rises.
    assert max(item["loss"] for item in report["losses"]) > 0
    assert "cost" not in report["groups"][0]["groups"][0]["metrics"]


def test_a_function_of_the_project_decides(learn: Learn, tmp_path: Path) -> None:
    (tmp_path / "steps").mkdir()
    (tmp_path / "steps/metrics.py").write_text(METRICS)
    space = "tune: {trials: 4, space: {max_depth: {int: [1, 4]}}}"
    found = learn(f"{TREE}, target: ok, features: [x], metric: 'steps.metrics:cost', {space}")
    assert (found["model"]["metric"], found["model"]["minimize"], found["metrics"]["cost"]) == ("cost", True, 0)
    best = min(trial["value"] for trial in found["report"]["trials"])
    assert found["report"]["leaderboard"][0]["metrics"]["cost"] == best
