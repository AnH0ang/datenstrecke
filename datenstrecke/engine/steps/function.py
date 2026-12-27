"""Python steps: plain functions whose type hints define inputs, outputs and settings.

The hints are read from the source text. The API must know them, and it never imports the code of a project.
"""

import ast
from collections.abc import Iterable, Iterator, Mapping
from typing import Any, Literal

from pydantic import BaseModel

from datenstrecke.engine.dataset import Kind
from datenstrecke.engine.errors import DefinitionError

type Hint = Literal["lazy", "eager", "model", "estimator", "score", "loss"]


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
    labels: str | None
    """The argument that takes the label column, for a function that trains a model."""

    @property
    def trains(self) -> bool:
        """Whether it fits an estimator for a train_python transform, and is no step of its own."""
        return "estimator" in self.outputs.values()

    @property
    def measures(self) -> bool:
        """Whether it measures a model on rows, and is no step of its own."""
        return "metric" in self.outputs

    @property
    def loss(self) -> bool:
        """Whether less of what it measures is better."""
        return "loss" in self.outputs.values()

    @property
    def lazy(self) -> bool:
        """A step that only transforms a plan. Its schema is known without data."""
        return {*self.inputs.values(), *self.outputs.values()} == {"lazy"}

    @property
    def ports(self) -> dict[str, Kind]:
        kinds: dict[Hint, Kind] = {"lazy": "table", "eager": "table", "model": "model", "estimator": "model"}
        return {name: kinds[hint] for name, hint in self.outputs.items() if hint in kinds}

    def params_check(self, given: Iterable[str]) -> None:
        """Raise an error when the settings of a transform do not fit the keyword arguments."""
        given, known = set(given), {param.name: param.required for param in self.params}
        for name in sorted(given - known.keys()):
            raise DefinitionError(f"{self.function} has no argument {name}", field=f"params.{name}")
        for name, required in known.items():
            if required and name not in given:
                raise DefinitionError(f"{self.function} needs the parameter {name}", field=f"params.{name}")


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
    """The functions of a module whose result is a frame, a model or a TypedDict of them, or that fit an estimator.

    A function that takes one frame and nothing else and returns a number measures a model.
    """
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
        outputs: dict[str, Hint] | None = {"model" if returned == "model" else "data": returned} if returned else None
        outputs = outputs or results.get(ast.unparse(item.returns))
        if type_name(item.returns) == "BaseEstimator":
            outputs = {"model": "estimator"}
        arguments = [*item.args.posonlyargs, *item.args.args]
        numbers: dict[str, Hint] = {"float": "score", "Loss": "loss"}
        measured = numbers.get(type_name(item.returns))
        if measured and [*hints_read(arguments).values()] == ["eager"] and len(arguments) == 1:
            outputs = {"metric": measured}
        if not outputs:
            continue
        contexts = [arg.arg for arg in arguments if type_name(arg.annotation) in ("Context", "RunContext")]
        labels = [arg.arg for arg in arguments if type_name(arg.annotation) == "Series"]
        yield StepFunction(
            function=f"{module}:{item.name}",
            file=path,
            line=item.lineno,
            description=(ast.get_docstring(item) or "").split("\n")[0],
            inputs=hints_read(arguments),
            outputs=outputs,
            params=[param_read(*pair) for pair in zip(item.args.kwonlyargs, item.args.kw_defaults, strict=True)],
            context=next(iter(contexts), None),
            labels=next(iter(labels), None),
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
