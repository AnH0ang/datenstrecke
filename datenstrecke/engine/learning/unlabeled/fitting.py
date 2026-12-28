"""Fits a model without a target. The features are prepared as they are for a model that has one."""

from typing import Any

import polars as pl

from datenstrecke.engine.learning.estimators import estimator_class
from datenstrecke.engine.learning.preparation import Preparer, Tools
from datenstrecke.engine.learning.recipe import Member, Recipe


def rows_prepare(recipe: Recipe, rows: pl.DataFrame, *, scaled: bool) -> tuple[Any, Any]:
    """The fitted preparation, and the table of numbers that it makes of the rows."""
    from sklearn.compose import ColumnTransformer

    table = recipe.matrix(rows)
    preparer = Preparer(Tools(), table, package="sklearn", scaled=scaled, classes=False, seed=recipe.seed)
    prepare = ColumnTransformer(preparer.steps(recipe.columns(rows.schema)), verbose_feature_names_out=False)
    return prepare, prepare.fit_transform(table)


def member_build(member: Member) -> Any:
    """The estimator, before it learns."""
    return estimator_class(member.estimator)(**{**member.fixed, **member.params})
