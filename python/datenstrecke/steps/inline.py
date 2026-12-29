"""Steps whose source text stands in the flow itself, in the `code` of a python transform."""

import linecache
import traceback
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

from datenstrecke.steps.function import StepFunction, steps_read
from datenstrecke.steps.loading import project_enter

INLINE = "<code>"
"""What a traceback calls the file of the code."""


def inline_describe(code: str) -> StepFunction | None:
    """The function that the transform runs: the last one with type hints. The ones above it are its helpers."""
    found = [step for step in steps_read(code, "", INLINE) if step.ports and not step.trains]
    # It has no module, so messages call it by its name alone.
    return found[-1].model_copy(update={"function": found[-1].function.removeprefix(":")}) if found else None


def inline_load(root: Path | None, code: str, name: str) -> Callable:
    """Run the code as a module of its own, which can import the modules of the project."""
    project_enter(root)
    # The lines, for the traceback in the log of a run.
    linecache.cache[INLINE] = (len(code), None, code.splitlines(keepends=True), INLINE)
    # The module is on no import path, so that a class it defines is pickled with a model and not by its name.
    module = ModuleType("inline")
    exec(compile(code, INLINE, "exec"), vars(module))
    return getattr(module, name)


def inline_line(error: BaseException) -> int | None:
    """The line of the code that an error comes from."""
    if isinstance(error, SyntaxError) and error.filename == INLINE:
        return error.lineno
    lines = [line for frame, line in traceback.walk_tb(error.__traceback__) if frame.f_code.co_filename == INLINE]
    return lines[-1] if lines else None
