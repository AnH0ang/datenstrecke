"""The text of modules that a project could have."""

MODELS = '''\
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
    """True above a value."""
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
'''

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

METRICS = '''\
import polars as pl

from datenstrecke import Loss


def profit(rows: pl.DataFrame) -> float:
    """What the chosen rows are worth."""
    return rows.filter("prediction")["y"].sum() - 40 * rows["prediction"].sum()


def chosen(rows: pl.DataFrame) -> float:
    return rows["prediction"].mean()


def cost(rows: pl.DataFrame) -> Loss:
    return (rows["ok"] != rows["prediction"]).sum() * 5.0


def untyped(rows):
    return 1.0
'''
