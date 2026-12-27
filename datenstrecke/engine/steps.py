"""Python steps: plain functions whose type hints define inputs, outputs and settings."""

import ast
import hashlib
import importlib
import inspect
import logging
import sys
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Literal, get_type_hints, is_typeddict

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.data import Kind
from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.learning import Model

type InputKind = Literal["lazy", "eager", "model"]

KINDS: dict[Any, InputKind] = {pl.LazyFrame: "lazy", pl.DataFrame: "eager", Model: "model"}
ANNOTATIONS: dict[str, InputKind] = {"LazyFrame": "lazy", "DataFrame": "eager", "Model": "model"}

# The project that is on the import path. The path belongs to the whole process, so there is at most one.
ENTERED: list[Path] = []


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


class StepSignature(BaseModel):
    inputs: dict[str, InputKind]
    params: list[StepParam]
    outputs: dict[str, InputKind] | None = None
    returns: InputKind | None = None
    context: str | None = None

    @property
    def lazy(self) -> bool:
        """A step that only transforms a plan. Its schema is known without data."""
        produced = list(self.outputs.values()) if self.outputs else [self.returns]
        return all(kind == "lazy" for kind in [*self.inputs.values(), *produced])

    def ports(self) -> dict[str, Kind] | None:
        """Output ports with their kinds. One result without a name takes the port of its kind."""
        if self.outputs:
            return {name: "model" if kind == "model" else "dataset" for name, kind in self.outputs.items()}
        if self.returns:
            return {"model": "model"} if self.returns == "model" else {"data": "dataset"}
        return None


class StepDescription(StepSignature):
    """A step as read from its source text. The API uses it, because it never imports project code."""

    function: str
    file: str
    line: int
    description: str = ""


def modules_forget(root: Path) -> None:
    """Drop imported project modules, so that the next import sees the files as they are."""
    for name, module in list(sys.modules.items()):
        origin = getattr(module, "__file__", None)
        # A folder without __init__.py is a module too. It has no file, only a path.
        places = [Path(place) for place in ([origin] if origin else getattr(module, "__path__", None) or [])]
        if any(place.is_relative_to(root) and ".venv" not in place.parts for place in places):
            del sys.modules[name]


def root_enter(root: Path) -> None:
    """Make imports resolve in this project and in no other. Most projects have a package called `steps`."""
    if root in ENTERED:
        return
    while ENTERED:
        previous = ENTERED.pop()
        modules_forget(previous)
        if str(previous) in sys.path:
            sys.path.remove(str(previous))
    sys.path.insert(0, str(root))
    ENTERED.append(root)


def step_load(root: Path | None, reference: str) -> Callable:
    module_name, function_name = reference.split(":")
    if root:
        root_enter(root)
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError as error:
        if error.name and module_name.startswith(error.name):
            raise DefinitionError(f"No module {module_name} in the project", field="function") from error
        raise
    if not hasattr(module, function_name):
        raise DefinitionError(f"{module_name} has no function {function_name}", field="function")
    return getattr(module, function_name)


def signature_read(function: Callable) -> StepSignature:
    hints = get_type_hints(function)
    returned = hints.pop("return", None)
    inputs: dict[str, InputKind] = {}
    params: list[StepParam] = []
    context = None
    for name, parameter in inspect.signature(function).parameters.items():
        hint = hints.get(name)
        if hint is RunContext:
            context = name
        elif hint in KINDS:
            inputs[name] = KINDS[hint]
        elif parameter.kind is inspect.Parameter.KEYWORD_ONLY:
            required = parameter.default is inspect.Parameter.empty
            default = None if required else parameter.default
            params.append(StepParam(name=name, type=inspect.formatannotation(hint), required=required, default=default))
        else:
            raise DefinitionError(f"Argument {name} needs a type hint: pl.LazyFrame, pl.DataFrame or Model")
    if is_typeddict(returned):
        outputs = {name: KINDS[hint] for name, hint in get_type_hints(returned).items()}
        return StepSignature(inputs=inputs, params=params, outputs=outputs, context=context)
    if returned not in KINDS:
        raise DefinitionError("The step needs a return type: pl.LazyFrame, pl.DataFrame, Model or a TypedDict")
    return StepSignature(inputs=inputs, params=params, returns=KINDS[returned], context=context)


def annotation_kind(annotation: ast.expr | None) -> InputKind | None:
    return ANNOTATIONS.get(ast.unparse(annotation).rsplit(".", 1)[-1]) if annotation else None


def steps_describe(files: Mapping[str, str]) -> list[StepDescription]:
    """Every step function in the project's Python files, read from the syntax tree."""
    found = []
    for path, text in sorted(files.items()):
        if not path.endswith(".py") or path.startswith("tests/"):
            continue
        try:
            tree = ast.parse(text)
        except SyntaxError:
            continue
        module = path.removesuffix(".py").replace("/", ".").removesuffix(".__init__")
        named = results_named(tree)
        for item in tree.body:
            if isinstance(item, ast.FunctionDef):
                described = step_describe(item, module, path, named)
                if described:
                    found.append(described)
    return found


def results_named(tree: ast.Module) -> dict[str, dict[str, InputKind]]:
    """The TypedDict classes of a module whose fields are frames or models: a step may return one."""
    found: dict[str, dict[str, InputKind]] = {}
    for item in tree.body:
        if isinstance(item, ast.ClassDef) and any(ast.unparse(base).endswith("TypedDict") for base in item.bases):
            fields = {
                line.target.id: kind
                for line in item.body
                if isinstance(line, ast.AnnAssign)
                and isinstance(line.target, ast.Name)
                and (kind := annotation_kind(line.annotation))
            }
            if fields:
                found[item.name] = fields
    return found


def step_describe(
    item: ast.FunctionDef, module: str, path: str, named: Mapping[str, dict[str, InputKind]]
) -> StepDescription | None:
    positional = [*item.args.posonlyargs, *item.args.args]
    inputs = {arg.arg: kind for arg in positional if (kind := annotation_kind(arg.annotation))}
    outputs = named.get(ast.unparse(item.returns)) if item.returns else None
    returns = None if outputs else annotation_kind(item.returns)
    if item.returns is None or (returns is None and not outputs):
        return None
    params = []
    for arg, default in zip(item.args.kwonlyargs, item.args.kw_defaults, strict=True):
        annotation = ast.unparse(arg.annotation) if arg.annotation else "Any"
        try:
            value = ast.literal_eval(default) if default else None
        except ValueError:
            value = None
        params.append(StepParam(name=arg.arg, type=annotation, required=default is None, default=value))
    return StepDescription(
        function=f"{module}:{item.name}",
        file=path,
        line=item.lineno,
        description=(ast.get_docstring(item) or "").split("\n")[0],
        inputs=inputs,
        params=params,
        outputs=outputs,
        returns=returns,
    )


def code_hash(files: Mapping[str, str], reference: str) -> str:
    """A hash over the syntax trees of a step's module and of every project module it imports."""
    modules = {path.removesuffix(".py").replace("/", ".").removesuffix(".__init__"): path for path in files}
    pending, seen = [reference.split(":")[0]], {}
    while pending:
        name = pending.pop()
        path = modules.get(name)
        if name in seen or path is None or not path.endswith(".py"):
            continue
        try:
            tree = ast.parse(files[path])
        except SyntaxError:
            seen[name] = files[path]
            continue
        seen[name] = ast.dump(tree)
        for item in ast.walk(tree):
            if isinstance(item, ast.Import):
                pending += [alias.name for alias in item.names]
            elif isinstance(item, ast.ImportFrom):
                parent = ".".join(name.split(".")[: -item.level]) if item.level else ""
                base = ".".join(part for part in (parent, item.module or "") if part)
                pending += [base, *(f"{base}.{alias.name}" for alias in item.names)]
    return hashlib.blake2b(repr(sorted(seen.items())).encode(), digest_size=8).hexdigest()
