"""Predictions that only rise, or only fall, as a feature rises."""

from collections.abc import Iterable, Mapping
from typing import Any, Literal

from datenstrecke.engine.learning.estimators import BOOSTERS, estimator_class, package_of

type Direction = Literal["increasing", "decreasing"]


def monotonic_argument(path: str) -> str | None:
    """The argument by which an estimator takes the constraints. None for one that cannot keep any."""
    if package_of(path) in BOOSTERS:
        return "monotone_constraints"
    return "monotonic_cst" if "monotonic_cst" in estimator_class(path)().get_params() else None


def constraints_of(path: str, columns: Iterable[str], monotonic: Mapping[str, Direction]) -> Any:
    """One number per column of the prepared table: 1 for rising, -1 for falling and 0 for free."""
    signs = {"increasing": 1, "decreasing": -1}
    found = [signs[monotonic[name]] if name in monotonic else 0 for name in columns]
    # XGBoost takes only a tuple, and CatBoost only a list.
    return tuple(found) if package_of(path) == "xgboost" else found
