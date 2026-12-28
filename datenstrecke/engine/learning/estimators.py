"""Any class with the interface of scikit-learn, by its import path."""

import importlib
from typing import Any

from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.learning.algorithms import BY_ESTIMATOR, Problem, Task

BOOSTERS = ("lightgbm", "xgboost", "catboost")
"""Packages whose classes take more arguments than they list."""


def package_of(path: str) -> str:
    return path.split(".")[0]


def problem_of(estimator: Any) -> Problem:
    from sklearn.utils import get_tags  # type: ignore[attr-defined]

    match get_tags(estimator).estimator_type:
        case "classifier":
            return "classification"
        case "regressor":
            return "regression"
        case "outlier_detector":
            return "anomalies"
        # A mixture estimates a density, and says to which part of it a row belongs.
        case "clusterer" | "density_estimator" if hasattr(estimator, "predict"):
            return "clustering"
    raise DefinitionError("The estimator is neither a classifier nor a regressor", field="estimator")


def task_of(estimator: Any) -> Task:
    """The task of an estimator that learns from a target."""
    found = problem_of(estimator)
    if found == "classification" or found == "regression":
        return found
    kind = "train_clusters" if found == "clustering" else "train_anomalies"
    name = type(estimator).__name__
    raise DefinitionError(f"{name} learns without a target. Use a {kind} transform for that", field="estimator")


def estimator_class(path: str) -> Any:
    module, _, name = path.rpartition(".")
    try:
        found = getattr(importlib.import_module(module), name)
    except (ImportError, AttributeError, ValueError) as error:
        package = package_of(path)
        missing = isinstance(error, ModuleNotFoundError) and error.name == package
        advice = f": the project has no package {package}. Add it with `uv add {package}`" if missing else ""
        raise DefinitionError(f"Cannot import the estimator {path}{advice}", field="estimator") from error
    # CatBoost has the interface, but does not derive from BaseEstimator.
    if not (isinstance(found, type) and hasattr(found, "fit") and hasattr(found, "get_params")):
        raise DefinitionError(f"{path} is not a scikit-learn estimator", field="estimator")
    return found


def estimator_defaults(path: str, seed: int) -> dict[str, Any]:
    """Arguments for a fixed seed and without messages."""
    if package_of(path) == "catboost":
        return {"random_state": seed, "verbose": False, "allow_writing_files": False}
    known = estimator_class(path)().get_params()
    defaults = {"random_state": seed} if "random_state" in known else {}
    if package_of(path) == "lightgbm":
        return {**defaults, "verbosity": -1}
    return {**defaults, "verbosity": 0} if "verbosity" in known else defaults


def estimator_build(path: str, params: dict[str, Any]) -> Any:
    from sklearn.calibration import CalibratedClassifierCV

    estimator = estimator_class(path)(**params)
    algorithm = BY_ESTIMATOR.get(path)
    graded = algorithm is None or algorithm.graded
    return estimator if graded else CalibratedClassifierCV(estimator, ensemble=False)


def weights_taken(path: str) -> bool:
    """Whether some rows can count more than others."""
    from sklearn.utils.validation import has_fit_parameter

    return has_fit_parameter(estimator_class(path)(), "sample_weight")
