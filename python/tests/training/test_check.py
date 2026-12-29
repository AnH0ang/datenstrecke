"""What the check says about a training before it runs. Some of it only Python knows, and the engine the rest."""

from pathlib import Path

import pytest

from tests.conftest import LAB, Folder
from tests.training.conftest import Checked
from tests.training.functions import METRICS

WIRED = "inputs: {data: lab}, outputs: {model: m}"
TREE = "tree.DecisionTreeClassifier"


def tree(fields: str, kind: str = "Classifier") -> str:
    return f"type: train, estimator: sklearn.tree.DecisionTree{kind}, {fields}"


def auto(fields: str) -> str:
    return f"type: train_auto, target: ok, {fields}"


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        (tree("target: okk, exclude: [y]"), "Column okk not found. Did you mean ok?"),
        (tree("target: ok, metric: rocauc"), "There is no metric rocauc. Did you mean roc_auc?"),
        (tree("target: ok, metric: profit"), "There is no metric profit"),
        (tree("target: ok, interval: 0.9"), "Only a regression has an interval"),
        (tree("target: y, calibrate: sigmoid", "Regressor"), "Only a classifier has probabilities"),
        (tree("target: y, balance: smote", "Regressor"), "Only a classifier has classes to balance"),
        (tree("target: ok, weight: w"), "Column w not found"),
        (tree("target: ok, weight: g"), "g is String and no number"),
        (tree("target: ok, features: [x], monotonic: {y: increasing}"), "y is no feature of the model"),
        (tree("target: ok, features: [g], monotonic: {g: increasing}"), "g is text, which neither rises nor falls"),
        (tree("target: ok, validation: {folds: 3, order: day}"), "Column day not found"),
        (tree("target: ok, validation: {folds: 3, order: x, by: [g]}"), "Give one of by or order"),
        (auto("task: regression"), "ok is Boolean. Set `task: classification`"),
        (auto("tune: {space: {C: {int: [1, 2]}}}"), "Each algorithm has a space of its own here"),
        (auto("algorithms: [magic]"), "There is no algorithm magic for classification"),
    ],
)
def test_what_the_engine_knows(lab: Folder, fields: str, message: str) -> None:
    lab.write("flows/main.yaml", f"{LAB}  fit: {{{WIRED}, {fields}}}\n")
    assert message in lab.problems()[0][1]


@pytest.mark.parametrize(
    ("fields", "field", "message"),
    [
        (
            tree("target: ok, params: {max_dept: 3}"),
            "params.max_dept",
            "DecisionTreeClassifier has no parameter max_dept. Did you mean max_depth?",
        ),
        (tree("target: ok").replace(TREE, "tree.Nope"), "estimator", "Cannot import the estimator sklearn.tree.Nope"),
        (tree("target: ok").replace(TREE, "base.clone"), "estimator", "sklearn.base.clone is not a scikit-learn"),
        (
            tree("target: ok").replace("sklearn.tree", "nowhere.tree"),
            "estimator",
            "the project has no package nowhere. Add it with `uv add nowhere`",
        ),
        (tree("target: ok, metric: 'steps.metrics:nope'"), "metric", "steps.metrics has no function nope"),
        (
            tree("target: ok, metric: 'steps.metrics:untyped'"),
            "metric",
            "steps.metrics:untyped needs type hints to measure",
        ),
        (
            tree("target: ok, balance: weights").replace(TREE, "neighbors.KNeighborsClassifier"),
            "balance",
            "KNeighborsClassifier counts every row the same and takes no weights",
        ),
        (
            tree("target: ok, monotonic: {x: increasing}").replace(TREE, "naive_bayes.GaussianNB"),
            "monotonic",
            "GaussianNB cannot keep a feature monotonic",
        ),
        (
            tree("target: ok, tune: {trials: 3}").replace(TREE, "naive_bayes.GaussianNB"),
            "tune",
            "There are no usual values for GaussianNB",
        ),
        # An estimator that the engine does not know may turn out to learn something else.
        (
            tree("target: y, calibrate: sigmoid").replace(TREE, "linear_model.HuberRegressor"),
            "calibrate",
            "Only a classifier has probabilities",
        ),
        (
            tree("target: ok, interval: 0.9").replace(TREE, "naive_bayes.GaussianNB"),
            "interval",
            "Only a regression has an interval",
        ),
        (auto("algorithms: [knn], balance: weights"), "balance", "KNeighborsClassifier counts every row the same"),
    ],
)
def test_what_only_python_knows(checked: Checked, tmp_path: Path, fields: str, field: str, message: str) -> None:
    (tmp_path / "steps").mkdir()
    (tmp_path / "steps/metrics.py").write_text(METRICS)
    place, said = checked(fields)
    assert place == field
    assert message in said


def test_the_engine_asks_python_and_shows_its_answer(lab: Folder) -> None:
    lab.write("steps/metrics.py", METRICS)
    lab.write("flows/main.yaml", f"""\
{LAB}
  fit: {{{WIRED}, {tree("target: ok, features: [x], params: {max_dept: 3}")}}}
  test:
    type: evaluate
    inputs: {{model: m, data: lab}}
    outputs: {{evaluation: e}}
    metrics: ['steps.metrics:profit']
    profit: {{true_positive: 1}}
""")  # fmt: skip
    assert dict(lab.problems()) == {
        "params.max_dept": "DecisionTreeClassifier has no parameter max_dept. Did you mean max_depth?",
        "metrics": "The field `profit` gives a metric with the same name as this function. Rename the function",
    }
