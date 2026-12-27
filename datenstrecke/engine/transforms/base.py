from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, ClassVar, Literal

import polars as pl
from pydantic import BaseModel, Field, NonNegativeInt

from datenstrecke.engine.data import Kind, Name
from datenstrecke.engine.durations import Duration
from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.family import Family
from datenstrecke.engine.learning import Model
from datenstrecke.engine.steps import StepDescription
from datenstrecke.engine.tracking import ModelManifest, Tracker

DATA = "data"
"""The port of the main dataset, on both sides."""

# Fields that do not change the data. Editing one rebuilds nothing.
COSMETIC = {"description", "group", "rebuild", "pool", "timeout", "retries"}


@dataclass(frozen=True)
class Port:
    """An input of a transform. A kind of None takes what the code asks for."""

    kind: Kind | None = "dataset"
    required: bool = True


@dataclass(frozen=True)
class Signature:
    """The ports of a transform, as far as its definition tells."""

    inputs: dict[str, Port]
    outputs: dict[str, Kind] | None
    """None means that only the code knows."""
    more: Port | None = None
    """What an input with another name must be. None means that no other input may be named."""


class Transform(Family, ABC):
    """One transform type: its YAML shape and its behaviour. It reads data nodes and writes data nodes."""

    registry: ClassVar[dict[str, type[Family]]] = {}
    takes: ClassVar[dict[str, Port]] = {DATA: Port()}
    more: ClassVar[Port | None] = None
    gives: ClassVar[dict[str, Kind]] = {DATA: "dataset"}
    always_stored: ClassVar[bool] = False

    type: str
    description: str = Field(default="", description="Markdown, shown on the canvas and in search")
    group: str | None = Field(default=None, description="Draws a frame around the nodes that share it")
    inputs: dict[Name, Name] = Field(default={}, description="Port to the data node it reads")
    outputs: dict[Name, Name] = Field(min_length=1, description="Port to the data node it writes")
    rebuild: Literal["auto", "explicit"] | None = Field(
        default=None, description="explicit runs the transform only when it or one of its outputs is a build target"
    )
    pool: str = Field(default="default", description="Worker pool to run on")
    timeout: Duration | None = Field(default=None, description="Maximum run time, such as 30m")
    retries: NonNegativeInt = Field(default=2, description="Extra attempts after an infrastructure failure")

    @classmethod
    def tag(cls) -> str:
        return cls.model_fields["type"].default

    @staticmethod
    def tag_of(value: Any) -> str | None:
        return value.get("type") if isinstance(value, dict) else getattr(value, "type", None)

    def signature(self, steps: Mapping[str, StepDescription]) -> Signature:
        """The ports. `steps` are the Python functions of the project, by reference."""
        return Signature(dict(self.takes), dict(self.gives), self.more)

    def mentions(self) -> list[tuple[str, str]]:
        """Field and input port, for every place in the settings that names one."""
        return []

    @property
    def explicit(self) -> bool:
        return self.rebuild == "explicit"

    def definition(self) -> dict[str, Any]:
        """The fields that decide the outputs."""
        return self.model_dump(mode="json", by_alias=True, exclude=COSMETIC, exclude_defaults=False)

    def problems(self) -> list[tuple[str, str]]:
        """Field and message of what can be told wrong from the definition alone."""
        return []


class LazyTransform(Transform, ABC):
    @abstractmethod
    def compile(self, inputs: Frames, context: Context) -> Frames:
        """Lazy plans of the outputs, by port."""


@dataclass(frozen=True)
class Execution:
    """What a transform that runs, rather than compiles, may use."""

    node: str
    outputs: dict[str, str]
    """Port to data node."""
    fingerprint: str
    frames: Frames
    models: dict[str, Model]
    context: Context
    tracker: Tracker
    tags: dict[str, str] = field(default_factory=dict)


class Report(BaseModel):
    """Evaluation curves and tables, small enough to live in the manifest."""

    curves: dict[str, list[list[float]]] = {}
    confusion: dict[str, Any] | None = None
    importance: list[tuple[str, float]] = []


@dataclass(frozen=True)
class Outcome:
    """What a transform that runs leaves in its one output."""

    frame: pl.DataFrame | None = None
    model: ModelManifest | None = None
    metrics: dict[str, float] = field(default_factory=dict)
    report: Report | None = None


class EagerTransform(Transform, ABC):
    always_stored: ClassVar[bool] = True

    @abstractmethod
    def run(self, execution: Execution) -> Outcome: ...
