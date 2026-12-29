"""The notebook of a version must give the same model as the build."""

import importlib.util
import sys
from pathlib import Path
from typing import Any

import polars as pl
import pytest

import datenstrecke as ds
from datenstrecke.errors import DefinitionError
from datenstrecke.learning.model import ModelManifest
from datenstrecke.learning.notebook import notebook_write
from datenstrecke.steps.loading import modules_forget
from datenstrecke.tracking import Tracker
from tests.conftest import LAB_ROWS, Folder
from tests.training.conftest import Learn, evaluate, learn, tracker

__all__ = ["evaluate", "learn", "tracker"]

pytest.importorskip("marimo")

FITS = """\
import polars as pl
from sklearn.base import BaseEstimator
from sklearn.tree import DecisionTreeClassifier


def fit_tree(rows: pl.DataFrame, labels: pl.Series, *, depth: int = 2) -> BaseEstimator:
    return DecisionTreeClassifier(max_depth=depth, random_state=0).fit(rows, labels)
"""
TREE = "type: train, estimator: sklearn.tree.DecisionTreeClassifier"
BOTH = "type: train_auto, algorithms: [linear, svm]"


def run(path: Path) -> dict[str, Any]:
    """The names that the cells of a notebook define."""
    spec = importlib.util.spec_from_file_location("again", path)
    assert spec
    assert spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["again"] = module
    spec.loader.exec_module(module)
    return dict(module.app.run()[1])


@pytest.mark.parametrize(
    "fields",
    [
        f"{TREE}, target: ok, exclude: [y, level], tune: {{trials: 2}}",
        f"{TREE}, target: level, features: [x, g], balance: weights, weight: y, validation: {{folds: 3, by: [x]}}",
        f"{TREE}, target: ok, features: [x, g], balance: smote, monotonic: {{x: increasing}}, calibrate: sigmoid",
        "type: train, estimator: lightgbm.LGBMRegressor, params: {n_estimators: 9, n_jobs: 1}, target: y, "
        "features: [x, g], monotonic: {x: increasing}, validation: {folds: 2, order: x}",
        "type: train, estimator: xgboost.XGBClassifier, params: {n_estimators: 9, n_jobs: 1}, target: level, "
        "features: [g, x], balance: oversample",
        f"{BOTH}, ensemble: blend, target: level, features: [x, g]",
        f"{BOTH}, ensemble: stack, target: ok, features: [g], balance: weights, calibrate: isotonic",
        "type: train_auto, task: regression, algorithms: [linear, lasso], ensemble: stack, target: y, features: [x, g]",
        "type: train_python, function: 'steps.fits:fit_tree', params: {depth: 3}, target: ok, features: [x]",
    ],
)
def test_the_notebook_gives_the_same_model(
    learn: Learn, tracker: Tracker, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fields: str
) -> None:
    if "xgboost" in fields:
        pytest.importorskip("xgboost")
    for folder in ("steps", "notebooks"):
        (tmp_path / folder).mkdir()
    (tmp_path / "steps/fits.py").write_text(FITS)
    manifest = ModelManifest.model_validate(learn(fields)["model"])
    text = notebook_write("m", manifest)
    (tmp_path / "notebooks/again.py").write_text(text)
    monkeypatch.setattr(ds, "dataset", lambda name: LAB_ROWS.lazy())
    monkeypatch.setattr(sys, "path", [*sys.path])
    modules_forget(tmp_path)
    again = run(tmp_path / "notebooks/again.py")["model"].predict(LAB_ROWS)
    built = tracker.model_load(manifest, {})
    built.interval = None
    assert again.equals(built.predict(LAB_ROWS)), text


def test_a_model_without_a_recipe_has_no_notebook(learn: Learn) -> None:
    manifest = ModelManifest.model_validate(learn(f"{TREE}, target: ok, features: [x]")["model"])
    with pytest.raises(DefinitionError, match="m comes from a python transform"):
        notebook_write("m", manifest.model_copy(update={"recipe": None}))


@pytest.mark.usefixtures("fresh_client")
def test_the_command_line_writes_a_notebook_that_runs(lab: Folder, monkeypatch: pytest.MonkeyPatch) -> None:
    # Only what has a snapshot can be read in a notebook.
    lab.write("flows/main.yaml", f"""\
datasets:
  lab: {{connection: files, path: lab.parquet, stored: true}}
transforms:
  fit: {{{TREE}, inputs: {{data: lab}}, outputs: {{model: m}}, target: ok, features: [x, g]}}
""")  # fmt: skip
    assert set(lab.statuses("m").values()) == {"built"}
    lab.write("notebooks/again.py", lab.export("m"))
    monkeypatch.chdir(lab.root)
    found = run(lab.root / "notebooks/again.py")
    assert isinstance(found["rows"], pl.DataFrame)
    assert found["model"].predict(LAB_ROWS).equals(lab.model("m").predict(LAB_ROWS))
