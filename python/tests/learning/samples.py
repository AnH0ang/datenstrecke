"""Rows with a known pattern, and models that learned it."""

from functools import cache

import numpy as np
import polars as pl
import pytest

from datenstrecke.learning.algorithms import ALGORITHMS, Algorithm
from datenstrecke.learning.estimators import estimator_defaults
from datenstrecke.learning.fitting import recipe_fit
from datenstrecke.learning.model import Model
from datenstrecke.learning.recipe import Member, Recipe

# Few trees on one core, because the tests run side by side.
SMALL = {
    "lightgbm": {"n_estimators": 40, "n_jobs": 1},
    "xgboost": {"n_estimators": 40, "n_jobs": 1},
    "catboost": {"iterations": 40, "thread_count": 1},
}


def rows_make(count: int = 400) -> pl.DataFrame:
    """Labels of every kind, which follow from `x` and `plan` and not from `noise`."""
    random = np.random.default_rng(1)
    x, noise = random.normal(size=count), random.normal(size=count)
    plan = random.choice(["free", "basic", "pro"], count)
    amount = 3 * x + (plan == "pro") * 2 + noise * 0.3
    return pl.DataFrame(
        {
            "x": x,
            "noise": noise,
            "plan": plan,
            "amount": amount,
            "ok": amount > 0.5,
            "level": np.where(amount < -1, "low", np.where(amount < 1, "mid", "high")),
        }
    )


def algorithm_of(name: str, task: str = "classification") -> Algorithm:
    return next(item for item in ALGORITHMS if (item.name, item.task) == (name, task))


def installed(algorithm: Algorithm) -> Algorithm:
    pytest.importorskip(algorithm.estimator.split(".")[0])
    return algorithm


def recipe_make(algorithm: Algorithm, target: str, **more: object) -> Recipe:
    params = {**algorithm.params, **SMALL.get(algorithm.name or "", {})}
    fixed = estimator_defaults(algorithm.estimator, 0)
    member = Member(name=algorithm.name or "other", estimator=algorithm.estimator, params=params, fixed=fixed)
    return Recipe.model_validate({"target": target, "features": ["x", "noise", "plan"], "members": [member], **more})


def model_make(recipe: Recipe, rows: pl.DataFrame, task: str = "classification") -> Model:
    return Model(recipe_fit(recipe, rows, task), recipe.features, recipe.target)  # type: ignore[arg-type]


CUSTOMERS = pl.DataFrame(
    {
        "spend": [float(i * 37 % 100) for i in range(400)],
        "age": [20 + i * 13 % 60 for i in range(400)],
        "plan": [("free", "basic", "pro")[i % 3] for i in range(400)],
        "noise": [float(i * 71 % 97) for i in range(400)],
    }
).with_columns(
    leaves=(pl.col("spend") < 40) | (pl.col("plan") == "free") & (pl.col("spend") < 70),
    level=pl.when(pl.col("spend") < 30).then(pl.lit("low")).when(pl.col("spend") < 70).then(pl.lit("mid"))
    .otherwise(pl.lit("top")),
    value=3 * pl.col("spend") + pl.col("age"),
)  # fmt: skip
"""Customers whose labels follow from rules that a person can read."""
FEATURES = ["spend", "age", "plan", "noise"]

TREE = "sklearn.tree.DecisionTreeClassifier"
LOGISTIC = "sklearn.linear_model.LogisticRegression"
FOREST = "sklearn.ensemble.RandomForestClassifier"
LINEAR = "sklearn.linear_model.LinearRegression"


def fitted(
    estimator: str, target: str, features: list[str] = FEATURES, rows: pl.DataFrame = CUSTOMERS, **params: object
) -> Model:
    return combined([Member(name="one", estimator=estimator, params=params)], target, features, rows)


def combined(
    members: list[Member], target: str, features: list[str] = FEATURES, rows: pl.DataFrame = CUSTOMERS, **more: object
) -> Model:
    recipe = Recipe.model_validate({"target": target, "features": features, "members": members, **more})
    estimator = recipe_fit(recipe, rows, "regression" if target == "value" else "classification")
    schema = {name: str(rows.schema[name]) for name in features}
    return Model(estimator, features, target, schema=schema, sample=rows)


# Trained when a test asks for them, because every process of pytest imports this file.
@cache
def leaves() -> Model:
    return fitted(TREE, "leaves", max_depth=4, random_state=0)


@cache
def level() -> Model:
    return fitted(TREE, "level", max_depth=4, random_state=0)


@cache
def value() -> Model:
    return fitted(LINEAR, "value")
