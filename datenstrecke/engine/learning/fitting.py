"""Fits what a recipe says on a Polars frame. The result is made of scikit-learn classes only."""

from collections.abc import Callable
from functools import partial
from typing import Any

import polars as pl

from datenstrecke.engine.errors import StepError
from datenstrecke.engine.learning.algorithms import BY_ESTIMATOR, Task
from datenstrecke.engine.learning.balance import oversample
from datenstrecke.engine.learning.ensemble import blend_fit, stack_fit
from datenstrecke.engine.learning.estimators import estimator_build, package_of
from datenstrecke.engine.learning.features import RARE, matrix, treatment
from datenstrecke.engine.learning.monotonic import constraints_of, monotonic_argument
from datenstrecke.engine.learning.preparation import preparation_build
from datenstrecke.engine.learning.recipe import Member, Recipe

COUNTED = ("xgboost", "catboost")
"""Packages whose classifiers want the classes as numbers from 0 on."""


def recipe_fit(recipe: Recipe, rows: pl.DataFrame, task: Task) -> Any:
    fits: dict[str, Callable[[pl.DataFrame], Any]] = {
        member.name: partial(member_fit, member, recipe, task=task) for member in recipe.members
    }
    given: dict[str, Any] = {"inputs": partial(matrix, features=recipe.features), "target": recipe.target}
    match recipe.ensemble:
        case "blend":
            return blend_fit(fits, rows, **given)
        case "stack":
            parts = recipe.validation.folded(5).divide(rows, recipe.target, task, recipe.seed)
            return stack_fit(fits, rows, **given, parts=parts)
        case _:
            return fits[recipe.name](rows)


def member_fit(member: Member, recipe: Recipe, rows: pl.DataFrame, *, task: Task) -> Any:
    """One estimator, fitted together with the preparation that each column type needs."""
    import numpy as np
    from sklearn.pipeline import make_pipeline
    from sklearn.utils.class_weight import compute_sample_weight

    numeric, text = columns_of(recipe, rows.schema)
    algorithm = BY_ESTIMATOR.get(member.estimator)
    prepare = preparation_build(numeric, text, scaled=bool(algorithm and algorithm.scaled), rare=RARE)
    table = prepare.fit_transform(matrix(rows, recipe.features))
    labels = rows[recipe.target].to_numpy()
    weights = rows[recipe.weight].to_numpy() if recipe.weight else None
    params = {**member.fixed, **member.params}
    if recipe.monotonic:
        if task == "classification" and len(np.unique(labels)) > 2:
            raise StepError("A feature can only be monotonic for a number or for two classes")
        columns = prepare.get_feature_names_out()
        params[str(monotonic_argument(member.estimator))] = constraints_of(member.estimator, columns, recipe.monotonic)
    if recipe.balance == "weights":
        weights = compute_sample_weight("balanced", labels) * (1 if weights is None else weights)
    elif recipe.balance:
        smote = recipe.balance == "smote"
        table, labels, weights = oversample(table, labels, weights, smote=smote, seed=recipe.seed)
    counted = task == "classification" and package_of(member.estimator) in COUNTED
    if counted:
        labels = np.unique(labels, return_inverse=True)[1]
    estimator = estimator_build(member.estimator, params)
    estimator.fit(table, labels, **({} if weights is None else {"sample_weight": weights}))
    fitted = make_pipeline(prepare, estimator)
    if not counted:
        return fitted
    # A blend of one gives the classes their names back.
    given: dict[str, Any] = {"inputs": partial(matrix, features=recipe.features), "target": recipe.target}
    return blend_fit({member.name: lambda _: fitted}, rows, **given)


def columns_of(recipe: Recipe, schema: pl.Schema) -> tuple[list[str], list[str]]:
    """The numeric features and the ones with text."""
    numeric = [name for name in recipe.features if treatment(name, schema[name]) == "numeric"]
    return numeric, [name for name in recipe.features if name not in numeric]
