"""Imports the steps of a project, and of no other."""

import importlib
import os
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.steps.function import StepFunction, steps_read

# The project that is on the import path. The path belongs to the whole process, so there is at most one.
ENTERED: list[Path] = []


def modules_of(root: Path) -> dict[str, ModuleType]:
    """The imported modules that belong to a project."""
    found, folder = {}, str(root)
    for name, module in list(sys.modules.items()):
        # A folder without __init__.py is a module too. It has no file, only a path.
        file = getattr(module, "__file__", None)
        for place in [file] if file else getattr(module, "__path__", None) or []:
            # Text is compared first. There are thousands of modules, and a Path for each would take long.
            if (
                os.fspath(place).startswith(folder)
                and Path(place).is_relative_to(root)
                and ".venv" not in Path(place).parts
            ):
                found[name] = module
    return found


def modules_entered() -> list[ModuleType]:
    """The imported modules of the project that is on the import path."""
    return [module for root in ENTERED for module in modules_of(root).values()]


def modules_forget(root: Path) -> None:
    """Drop imported project modules, so that the next import sees the files as they are."""
    for name in modules_of(root):
        del sys.modules[name]


def project_enter(root: Path | None) -> None:
    """Put this project on the import path and no other. Most projects have a package called `steps`."""
    if root and root not in ENTERED:
        for previous in ENTERED:
            modules_forget(previous)
            sys.path.remove(str(previous))
        sys.path.insert(0, str(root))
        ENTERED[:] = [root]


def step_load(root: Path | None, reference: str) -> Callable:
    """Import a function from this project and from no other."""
    project_enter(root)
    module, name = reference.split(":")
    try:
        loaded = importlib.import_module(module)
    except ModuleNotFoundError as error:
        if error.name and module.startswith(error.name):
            raise DefinitionError(f"No module {module} in the project", field="function") from error
        raise
    if not hasattr(loaded, name):
        raise DefinitionError(f"{module} has no function {name}", field="function")
    return getattr(loaded, name)


def function_describe(function: Callable) -> StepFunction | None:
    """The description of a function that is loaded, from the file that defines it."""
    file = sys.modules[function.__module__].__file__ or ""
    steps = steps_read(Path(file).read_text(), function.__module__, file)
    return next((step for step in steps if step.function.endswith(f":{function.__name__}")), None)


def step_of(function: Callable, reference: str) -> StepFunction:
    """The description of a function that a python transform runs."""
    step = function_describe(function)
    if step is None:
        hints = "pl.LazyFrame, pl.DataFrame or Model"
        raise DefinitionError(f"{reference} needs type hints for its inputs and its result: {hints}", field="function")
    if step.trains:
        raise DefinitionError(f"{reference} fits an estimator. Run it with a train_python transform", field="function")
    if step.measures:
        raise DefinitionError(
            f"{reference} measures a model. Name it in the metric of a train transform", field="function"
        )
    return step


def trainer_of(function: Callable, reference: str) -> StepFunction:
    """The description of a function that a train_python transform runs."""
    step = function_describe(function)
    if step is None or not step.trains or not step.labels or [*step.inputs.values()] != ["eager"]:
        hints = "a pl.DataFrame for the features, a pl.Series for the labels, and BaseEstimator as its result"
        raise DefinitionError(f"{reference} needs type hints to train a model: {hints}", field="function")
    return step


def measure_of(function: Callable, reference: str) -> StepFunction:
    """The description of a function that measures a model."""
    step = function_describe(function)
    if step is None or not step.measures:
        hints = "one pl.DataFrame for the rows with their prediction, and float or datenstrecke.Loss as its result"
        raise DefinitionError(f"{reference} needs type hints to measure a model: {hints}", field="metric")
    return step
