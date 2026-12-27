"""The notebook of a version must give the same model as the build."""

import importlib.util
import sys
from pathlib import Path

import pytest

from datenstrecke.engine.learning.notebook import notebook_write
from datenstrecke.engine.steps.loading import modules_forget
from datenstrecke.engine.tests.conftest import Folder, train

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


@pytest.mark.parametrize(
    "fields",
    [
        f"{TREE}, target: ok, exclude: [y, level], tune: {{trials: 2}}",
        f"{TREE}, target: level, features: [x, g], balance: weights, weight: y, validation: {{folds: 3, by: [x]}}",
        f"{TREE}, target: ok, features: [x, g], balance: smote, monotonic: {{x: increasing}}, calibrate: sigmoid",
        (
            "type: train, estimator: lightgbm.LGBMRegressor, params: {n_estimators: 9, n_jobs: 1}, target: y, "
            "features: [x, g], monotonic: {x: increasing}, validation: {folds: 2, order: x}"
        ),
        (
            "type: train, estimator: xgboost.XGBClassifier, params: {n_estimators: 9, n_jobs: 1}, target: level, "
            "features: [g, x], balance: oversample"
        ),
        f"{BOTH}, ensemble: blend, target: level, features: [x, g]",
        f"{BOTH}, ensemble: stack, target: ok, features: [g], balance: weights, calibrate: isotonic",
        "type: train_auto, task: regression, algorithms: [linear, lasso], ensemble: stack, target: y, features: [x, g]",
        "type: train_python, function: 'steps.fits:fit_tree', params: {depth: 3}, target: ok, features: [x]",
    ],
)
def test_the_notebook_gives_the_same_model(lab: Folder, monkeypatch: pytest.MonkeyPatch, fields: str) -> None:
    if "xgboost" in fields:
        pytest.importorskip("xgboost")
    lab.write("steps/fits.py", FITS)
    # Only what has a snapshot can be read in a notebook.
    copy = "  copy: {type: sync, inputs: {data: lab}, outputs: {data: rows}}\n"
    manifest = train(lab, copy + f"  fit: {{{fields}, inputs: {{data: rows}}, outputs: {{model: m}}}}\n")
    assert manifest.model
    text = notebook_write("m", manifest.model)
    lab.write("notebooks/again.py", text)
    monkeypatch.chdir(lab.root)
    monkeypatch.setattr(sys, "path", [*sys.path])
    modules_forget(lab.root)
    rows = lab.frame("rows").collect()
    again = run(lab.root / "notebooks/again.py")["model"].predict(rows)
    built = lab.local().tracker().model_load(manifest.model, {})
    built.interval = None
    assert again.equals(built.predict(rows)), text


def run(path: Path) -> dict:
    spec = importlib.util.spec_from_file_location("again", path)
    assert spec
    assert spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["again"] = module
    spec.loader.exec_module(module)
    return dict(module.app.run()[1])
