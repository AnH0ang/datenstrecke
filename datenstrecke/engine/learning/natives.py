"""Categories that reach boosted trees as they are. The trees then divide them into groups by themselves."""

from collections.abc import Iterable
from typing import Any

from datenstrecke.engine.learning.columns import Column
from datenstrecke.engine.learning.estimators import BOOSTERS


def natives_of(columns: list[Column], package: str) -> list[str]:
    """The features that an estimator of this package gets without an encoding. Others get one column per value."""
    found = [column.name for column in columns if column.kind == "category" and column.way.encode == "native"]
    return found if package in BOOSTERS else []


def natives_told(package: str, names: Iterable[str], natives: list[str]) -> tuple[dict[str, Any], dict[str, Any]]:
    """What tells an estimator which columns are categories: arguments for its class, and for `fit`."""
    marks = [name in natives for name in names]
    places = [place for place, mark in enumerate(marks) if mark]
    if package == "lightgbm":
        return {}, {"categorical_feature": places}
    if package == "xgboost":
        return {"enable_categorical": True, "feature_types": ["c" if mark else "q" for mark in marks]}, {}
    return {"cat_features": places}, {}
