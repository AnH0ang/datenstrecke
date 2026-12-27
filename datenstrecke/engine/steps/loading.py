"""Imports the steps of a project, and of no other."""

import importlib
import sys
from collections.abc import Callable
from pathlib import Path

from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.steps.function import StepFunction, steps_read

# The project that is on the import path. The path belongs to the whole process, so there is at most one.
ENTERED: list[Path] = []


def modules_forget(root: Path) -> None:
    """Drop imported project modules, so that the next import sees the files as they are."""
    for name, module in list(sys.modules.items()):
        # A folder without __init__.py is a module too. It has no file, only a path.
        file = getattr(module, "__file__", None)
        places = [Path(place) for place in ([file] if file else getattr(module, "__path__", None) or [])]
        if any(place.is_relative_to(root) and ".venv" not in place.parts for place in places):
            del sys.modules[name]


def step_load(root: Path | None, reference: str) -> Callable:
    """Import a function from this project and from no other. Most projects have a package called `steps`."""
    if root and root not in ENTERED:
        for previous in ENTERED:
            modules_forget(previous)
            sys.path.remove(str(previous))
        sys.path.insert(0, str(root))
        ENTERED[:] = [root]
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


def step_of(function: Callable, reference: str) -> StepFunction:
    """The description of a function that is loaded, from the file that defines it."""
    file = sys.modules[function.__module__].__file__ or ""
    for step in steps_read(Path(file).read_text(), function.__module__, file):
        if step.function.endswith(f":{function.__name__}"):
            return step
    hints = "pl.LazyFrame, pl.DataFrame or Model"
    raise DefinitionError(f"{reference} needs type hints for its inputs and its result: {hints}", field="function")
