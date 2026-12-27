"""Any class with the interface of scikit-learn, by its import path."""

import importlib
from typing import Any, Literal

from datenstrecke.engine.errors import DefinitionError

type Task = Literal["classification", "regression"]


def task_of(estimator: Any) -> Task:
    from sklearn.base import is_classifier, is_regressor

    if is_classifier(estimator):
        return "classification"
    if is_regressor(estimator):
        return "regression"
    raise DefinitionError("The estimator is neither a classifier nor a regressor", field="estimator")


def estimator_class(path: str) -> Any:
    from sklearn.base import BaseEstimator

    module, _, name = path.rpartition(".")
    try:
        found = getattr(importlib.import_module(module), name)
    except (ImportError, AttributeError, ValueError) as error:
        raise DefinitionError(f"Cannot import the estimator {path}", field="estimator") from error
    if not (isinstance(found, type) and issubclass(found, BaseEstimator)):
        raise DefinitionError(f"{path} is not a scikit-learn estimator", field="estimator")
    return found


def estimator_build(path: str, params: dict[str, Any], seed: int) -> Any:
    """The estimator with a fixed seed and without its progress messages."""
    found = estimator_class(path)
    known = found().get_params()
    defaults = {"random_state": seed} if "random_state" in known else {}
    if path.startswith("lightgbm."):
        defaults["verbosity"] = -1
    elif "verbosity" in known:
        defaults["verbosity"] = 0
    return found(**{**defaults, **params})
