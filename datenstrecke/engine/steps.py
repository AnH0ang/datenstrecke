"""Python steps: plain functions whose type hints define inputs, outputs and settings.

The hints are read from the source text. The API must know them, and it never imports the code of a project.
"""

import ast
import importlib
import logging
import sys
import tempfile
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

from datenstrecke.engine.dataset import Kind
from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.hashing import digest

type Hint = Literal["lazy", "eager", "model"]


@dataclass(frozen=True)
class RunContext:
    """What a step gets when it asks for `ctx: Context`."""

    run_date: date
    environment: str
    params: dict[str, Any]
    logger: logging.Logger
    scratch: Path = field(default_factory=lambda: Path(tempfile.mkdtemp(prefix="datenstrecke-")))

    @classmethod
    def of(cls, context: Context) -> "RunContext":
        return cls(context.run_date, context.environment, context.params, logging.getLogger("datenstrecke.step"))


class StepParam(BaseModel):
    name: str
    type: str
    required: bool
    default: Any = None


class StepFunction(BaseModel):
    """A step function as its source text describes it."""

    function: str
    file: str
    line: int
    description: str
    inputs: dict[str, Hint]
    outputs: dict[str, Hint]
    """By port. One result without a name takes the port `data` or `model`."""
    params: list[StepParam]
    context: str | None
    """The argument that takes the context of the run."""

    @property
    def lazy(self) -> bool:
        """A step that only transforms a plan. Its schema is known without data."""
        return {*self.inputs.values(), *self.outputs.values()} == {"lazy"}

    @property
    def ports(self) -> dict[str, Kind]:
        return {name: "model" if hint == "model" else "table" for name, hint in self.outputs.items()}


# ------------------------------------------------------------------ reading


def module_name(path: str) -> str:
    return path.removesuffix(".py").replace("/", ".").removesuffix(".__init__")


def steps_describe(files: Mapping[str, str]) -> dict[str, StepFunction]:
    """Every step function in the Python files of a project, by its reference."""
    found = {}
    for path, text in sorted(files.items()):
        if path.endswith(".py") and not path.startswith("tests/"):
            found |= {step.function: step for step in steps_read(text, module_name(path), path)}
    return found


def steps_read(text: str, module: str, path: str) -> Iterator[StepFunction]:
    """The functions of a module whose result is a frame, a model or a TypedDict of them."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return
    # A TypedDict whose fields are frames or models names several results.
    results = {
        item.name: hints_read(line for line in item.body if isinstance(line, ast.AnnAssign))
        for item in tree.body
        if isinstance(item, ast.ClassDef) and any(ast.unparse(base).endswith("TypedDict") for base in item.bases)
    }
    for item in tree.body:
        if not isinstance(item, ast.FunctionDef) or item.returns is None:
            continue
        returned = hint_of(item.returns)
        outputs = {"model" if returned == "model" else "data": returned} if returned else None
        outputs = outputs or results.get(ast.unparse(item.returns))
        if not outputs:
            continue
        arguments = [*item.args.posonlyargs, *item.args.args]
        contexts = [arg.arg for arg in arguments if type_name(arg.annotation) in ("Context", "RunContext")]
        yield StepFunction(
            function=f"{module}:{item.name}",
            file=path,
            line=item.lineno,
            description=(ast.get_docstring(item) or "").split("\n")[0],
            inputs=hints_read(arguments),
            outputs=outputs,
            params=[param_read(*pair) for pair in zip(item.args.kwonlyargs, item.args.kw_defaults, strict=True)],
            context=next(iter(contexts), None),
        )


def type_name(annotation: ast.expr | None) -> str:
    """The name of a type without its module: `LazyFrame` for `pl.LazyFrame`."""
    return ast.unparse(annotation).strip("'\"").rsplit(".", 1)[-1] if annotation else ""


def hint_of(annotation: ast.expr | None) -> Hint | None:
    hints: dict[str, Hint] = {"LazyFrame": "lazy", "DataFrame": "eager", "Model": "model"}
    return hints.get(type_name(annotation))


def hints_read(items: Any) -> dict[str, Hint]:
    """The arguments or the fields that are a frame or a model."""
    named = ((item.arg if isinstance(item, ast.arg) else ast.unparse(item.target), item.annotation) for item in items)
    return {name: hint for name, annotation in named if (hint := hint_of(annotation))}


def param_read(argument: ast.arg, default: ast.expr | None) -> StepParam:
    try:
        value = ast.literal_eval(default) if default else None
    except ValueError:
        value = None
    hint = ast.unparse(argument.annotation) if argument.annotation else "Any"
    return StepParam(name=argument.arg, type=hint, required=default is None, default=value)


def code_hash(files: Mapping[str, str], reference: str) -> str:
    """A hash over the syntax trees of a step's module and of every project module it imports."""
    modules = {module_name(path): text for path, text in files.items() if path.endswith(".py")}
    pending, seen = [reference.split(":")[0]], {}
    while pending:
        name = pending.pop()
        if name in seen or name not in modules:
            continue
        try:
            tree = ast.parse(modules[name])
        except SyntaxError:
            seen[name] = modules[name]
            continue
        seen[name] = ast.dump(tree)
        for item in ast.walk(tree):
            if isinstance(item, ast.Import):
                pending += [alias.name for alias in item.names]
            elif isinstance(item, ast.ImportFrom):
                parent = name.split(".")[: -item.level] if item.level else []
                base = ".".join([*parent, *([item.module] if item.module else [])])
                pending += [base, *(f"{base}.{alias.name}" for alias in item.names)]
    return digest(repr(sorted(seen.items())))


# ------------------------------------------------------------------ loading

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
