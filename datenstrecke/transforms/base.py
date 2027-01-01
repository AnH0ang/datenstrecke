from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, ClassVar, Literal

import polars as pl
from pydantic import Field, NonNegativeInt

from datenstrecke.connections.types.reading import Reading
from datenstrecke.core.durations import Duration
from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.expressions import Context, Frames
from datenstrecke.core.family import BaseTyped
from datenstrecke.core.kinds import Kind
from datenstrecke.core.names import Name
from datenstrecke.learning.model import ModelManifest, ModelSpec
from datenstrecke.learning.report import Report
from datenstrecke.learning.tracking import Tracker
from datenstrecke.steps.function import StepFunction
from datenstrecke.transforms.ports import DATA, Port, Signature


@dataclass(frozen=True)
class Trial:
    """What is known about the inputs before any row is read, for the static check."""

    context: Context
    frames: Frames
    """Tables without rows that have the right columns, by port."""
    models: dict[str, ModelSpec]
    """The models that something is known about, by port."""
    stages: list[pl.Schema] = field(default_factory=list)
    """Filled by a query: the schema before the first op and after each op."""


@dataclass(frozen=True)
class Execution:
    """What a transform may use while it runs."""

    context: Context
    frames: Frames
    tracker: Tracker
    tags: dict[str, str]
    """What a logged model says about where it comes from."""


@dataclass(frozen=True)
class Outcome:
    """What a transform leaves in one of its outputs."""

    frame: pl.LazyFrame | None = None
    model: ModelManifest | None = None
    metrics: dict[str, float] = field(default_factory=dict)
    report: Report | None = None
    sample: pl.DataFrame | None = None
    """Some of the rows that a model learned from."""
    reading: Reading | None = None
    """Which files were read, for a dataset that reads only the ones that have changed."""


class BaseTransform(BaseTyped, ABC):
    """One transform type: its YAML shape and its behaviour. It reads datasets and writes datasets."""

    registry: ClassVar[dict[str, Any]] = {}
    takes: ClassVar[dict[str, Port]] = {DATA: Port()}
    more: ClassVar[Port | None] = None
    gives: ClassVar[dict[str, Kind]] = {DATA: "table"}

    description: str = Field(default="", description="Markdown, shown on the canvas and in search")
    group: str | None = Field(
        default=None, description="Draws a frame around the nodes that share it. sales/cleaning is one in another"
    )
    inputs: dict[Name, Name] = Field(default={}, description="Port to the dataset it reads")
    outputs: dict[Name, Name] = Field(min_length=1, description="Port to the dataset it writes")
    rebuild: Literal["auto", "explicit"] | None = Field(
        default=None, description="explicit runs the transform only when it or one of its outputs is a build target"
    )
    enabled: bool = Field(
        default=True, description="false leaves the transform out of every build. What it wrote before stays"
    )
    pool: str = Field(default="default", description="Worker pool to run on")
    timeout: Duration | None = Field(default=None, description="Maximum run time, such as 30m")
    retries: NonNegativeInt = Field(default=2, description="Extra attempts after an infrastructure failure")

    @property
    def explicit(self) -> bool:
        return self.rebuild == "explicit"

    def definition(self) -> dict[str, Any]:
        """The fields that decide the outputs. Editing any other one rebuilds nothing."""
        cosmetic = {"description", "group", "rebuild", "enabled", "pool", "timeout", "retries"}
        return self.model_dump(mode="json", by_alias=True, exclude=cosmetic)

    def scripts(self) -> list[str]:
        """The Python code that stands in the definition itself. Writing it takes the scope for code."""
        return []

    def code_hash(self, files: Mapping[str, str]) -> str:
        """A hash of the Python code that it runs, if it runs some."""
        return ""

    def signature(self, functions: Mapping[str, StepFunction]) -> Signature:
        """The ports. `functions` are the Python functions of the project, by reference."""
        return Signature(self.takes, self.gives, self.more)

    def mentions(self) -> list[tuple[str, str]]:
        """Field and input port, for every place in the settings that names one."""
        return []

    def problems(self) -> list[tuple[str, str]]:
        """Field and message of what can be told wrong from the definition alone."""
        return []

    @abstractmethod
    def check(self, trial: Trial) -> dict[str, pl.LazyFrame | ModelSpec]:
        """What each output will hold, by port. An output that only a build can tell is left out."""

    @abstractmethod
    def run(self, execution: Execution) -> dict[str, Outcome]:
        """Compute the outputs, by port."""

    def export(self, name: str, context: Context) -> str:
        """The transform as Polars code. The result is a valid Python step: its arguments are the input ports."""
        body = self.body(context)
        if not body:
            raise DefinitionError(
                f"{name} is a {self.type} transform. Only transforms of rows without code of their own export to code"
            )
        arguments = ", ".join(f"{port}: pl.LazyFrame" for port in self.inputs)
        imports, results, returned = ["import polars as pl"], [], "pl.LazyFrame"
        if any("(ds." in line for line in body):
            imports.insert(0, "import datenstrecke as ds")
        if len(self.outputs) > 1:
            # A function names several results with the fields of a TypedDict.
            imports[:0], returned = ["from typing import TypedDict", ""], "Outputs"
            results = ["class Outputs(TypedDict):", *(f"    {port}: pl.LazyFrame" for port in self.outputs), "", ""]
        signature = f"def {name}({arguments}) -> {returned}:"
        return "\n".join([*imports, "", "", *results, signature, *body, ""])

    def body(self, context: Context) -> list[str]:
        """The lines of the exported step. Empty when the transform cannot be exported."""
        return []


class BaseLazyTransform(BaseTransform, ABC):
    """A transform that is only a plan. What reads its outputs can read through it."""

    blamed: ClassVar[str] = ""
    """The field at which an error of the plan is shown."""

    @abstractmethod
    def compile(self, inputs: Frames, context: Context) -> Frames:
        """Lazy plans of the outputs, by port."""

    def check(self, trial: Trial) -> dict[str, pl.LazyFrame | ModelSpec]:
        return {**self.compile(trial.frames, trial.context)}

    def run(self, execution: Execution) -> dict[str, Outcome]:
        return {port: Outcome(frame) for port, frame in self.compile(execution.frames, execution.context).items()}
