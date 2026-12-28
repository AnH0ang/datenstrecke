"""Fits what a recipe says on a Polars frame. The result is made of scikit-learn classes only."""

from functools import partial
from typing import Any

import polars as pl

from datenstrecke.engine.errors import StepError
from datenstrecke.engine.learning.algorithms import BY_ESTIMATOR, Task
from datenstrecke.engine.learning.balance import oversample
from datenstrecke.engine.learning.ensemble import blend_fit, stack_fit
from datenstrecke.engine.learning.estimators import BOOSTERS, estimator_build, package_of
from datenstrecke.engine.learning.monotonic import constraints_of, monotonic_argument
from datenstrecke.engine.learning.natives import natives_of, natives_told
from datenstrecke.engine.learning.preparation import Preparer, Tools
from datenstrecke.engine.learning.recipe import Member, Recipe
from datenstrecke.engine.learning.selection import columns_choose
from datenstrecke.engine.learning.stopping import limited, trees_best, watching

COUNTED = ("xgboost", "catboost")
"""Packages whose classifiers want the classes as numbers from 0 on."""


def recipe_fit(recipe: Recipe, rows: pl.DataFrame, task: Task) -> Any:
    fits = {member.name: partial(member_fit, member, recipe, task=task) for member in recipe.members}
    given: dict[str, Any] = {"inputs": recipe.matrix, "target": recipe.target}
    match recipe.ensemble:
        case "blend":
            return blend_fit(fits, rows, **given)
        case "stack":
            parts = recipe.validation.folded(5).divide(rows, recipe.target, task, recipe.seed)
            return stack_fit(fits, rows, **given, parts=parts)
        case _:
            return fits[recipe.name](rows)


def member_fit(member: Member, recipe: Recipe, rows: pl.DataFrame, *, task: Task) -> Any:
    """One estimator, fitted together with the preparation that each column needs."""
    fit = partial(pipeline_fit, member, recipe, task=task)
    if stops_early(member, recipe):
        # How many trees are enough is seen on rows that are held out for it. Then it learns from every row.
        [(rest, held)] = recipe.validation.once().divide(rows, recipe.target, task, recipe.seed)
        fitted = fit(rows, **trees_best(fit(rest, held=held)[-1]))
    else:
        fitted = fit(rows)
    if not (task == "classification" and package_of(member.estimator) in COUNTED):
        return fitted
    # A blend of one gives the classes their names back.
    return blend_fit({member.name: lambda _: fitted}, rows, inputs=recipe.matrix, target=recipe.target)


def stops_early(member: Member, recipe: Recipe) -> bool:
    return recipe.early_stopping is not None and package_of(member.estimator) in BOOSTERS


def pipeline_fit(
    member: Member, recipe: Recipe, rows: pl.DataFrame, *, task: Task, held: pl.DataFrame | None = None, **more: Any
) -> Any:
    """The preparation and the estimator, which stops early on the rows in `held`. `more` are arguments for it."""
    import numpy as np
    from sklearn.compose import ColumnTransformer
    from sklearn.pipeline import make_pipeline
    from sklearn.utils.class_weight import compute_sample_weight

    package, classes = package_of(member.estimator), task == "classification"
    algorithm, columns = BY_ESTIMATOR.get(member.estimator), recipe.columns(rows.schema)
    table, labels = recipe.matrix(rows), rows[recipe.target].to_numpy()
    scaled = bool(algorithm and algorithm.scaled)
    preparer = Preparer(Tools(), table, package=package, scaled=scaled, classes=classes, seed=recipe.seed)
    steps: list[Any] = [ColumnTransformer(preparer.steps(columns), verbose_feature_names_out=False)]
    prepared = steps[0].fit_transform(table, labels)
    if recipe.select:
        best = None if recipe.select == "useful" else recipe.select
        steps.append(columns_choose(prepared, labels, best=best, classes=classes, seed=recipe.seed))
        prepared = steps[1].transform(prepared)
    params = {**member.fixed, **member.params}
    if stops_early(member, recipe):
        params = {**limited(member.estimator, params), **more}
    weights = rows[recipe.weight].to_numpy() if recipe.weight else None
    given: dict[str, Any] = {}
    if recipe.monotonic:
        if classes and len(np.unique(labels)) > 2:
            raise StepError("A feature can only be monotonic for a number or for two classes")
        names = make_pipeline(*steps).get_feature_names_out()
        params[str(monotonic_argument(member.estimator))] = constraints_of(member.estimator, names, recipe.monotonic)
    if natives := natives_of(columns, package):
        told, given = natives_told(package, make_pipeline(*steps).get_feature_names_out(), natives)
        params |= told
    if recipe.balance == "weights":
        weights = compute_sample_weight("balanced", labels) * (1 if weights is None else weights)
    elif recipe.balance:
        smote = recipe.balance == "smote"
        prepared, labels, weights = oversample(prepared, labels, weights, smote=smote, seed=recipe.seed)
    known = np.unique(labels)
    # A search for the number of trees needs no names of the classes, and LightGBM does not know them there.
    counted = classes and (package in COUNTED or held is not None)
    estimator = estimator_build(member.estimator, params)
    if held is not None and recipe.early_stopping:
        # A class that is missing among the rows to learn from cannot be predicted.
        held = held.filter(pl.col(recipe.target).is_in(known.tolist())) if classes else held
        others, truth = recipe.matrix(held), held[recipe.target].to_numpy()
        for step in steps:
            others = step.transform(others)
        counts = held[recipe.weight].to_numpy() if recipe.weight else None
        if recipe.balance:
            counts = compute_sample_weight("balanced", truth) * (1 if counts is None else counts)
        truth = np.searchsorted(known, truth) if counted else truth
        given |= watching(estimator, others, truth, counts, patience=recipe.early_stopping)
    if weights is not None:
        given["sample_weight"] = weights
    estimator.fit(prepared, np.searchsorted(known, labels) if counted else labels, **given)
    return make_pipeline(*steps, estimator)
