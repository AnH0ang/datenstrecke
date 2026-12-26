from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Annotated, Any, ClassVar, Literal

import polars as pl
from pydantic import BaseModel, Field, NonNegativeInt, StringConstraints

from datenstrecke.engine.checks import Check
from datenstrecke.engine.durations import Duration
from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.family import Family
from datenstrecke.engine.learning import Model
from datenstrecke.engine.tracking import ModelManifest, Tracker

Name = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$")]
Reference = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)?$")]
Kind = Literal["dataset", "model", "receipt"]

# Fields that do not change the data. Editing one rebuilds nothing.
COSMETIC = {"description", "columns", "group", "materialize", "rebuild", "checks", "pool", "timeout", "retries"}


class Node(Family, ABC):
    """One node type: its YAML shape and its behaviour."""

    registry: ClassVar[dict[str, type[Family]]] = {}
    kind: ClassVar[Kind] = "dataset"
    always_stored: ClassVar[bool] = False

    type: str
    description: str = Field(default="", description="Markdown, shown on the canvas and in search")
    columns: dict[str, str] = Field(default={}, description="Descriptions of output columns")
    group: str | None = Field(default=None, description="Draws a frame around the nodes that share it")
    materialize: bool | None = Field(default=None, description="false inlines the node into its consumers")
    rebuild: Literal["auto", "explicit"] | None = Field(
        default=None, description="explicit rebuilds the node only when it is a build target"
    )
    checks: list[Check] = Field(default=[], description="Assertions on the output")
    pool: str = Field(default="default", description="Worker pool to run on")
    timeout: Duration | None = Field(default=None, description="Maximum run time, such as 30m")
    retries: NonNegativeInt = Field(default=2, description="Extra attempts after an infrastructure failure")

    @classmethod
    def tag(cls) -> str:
        return cls.model_fields["type"].default

    @staticmethod
    def tag_of(value: Any) -> str | None:
        return value.get("type") if isinstance(value, dict) else getattr(value, "type", None)

    @abstractmethod
    def references(self) -> dict[str, str]:
        """Local input name to upstream reference."""

    def expects(self, local: str) -> Kind | None:
        """The kind of an input. None means that the node finds out when it runs."""
        return "dataset"

    def outputs(self) -> list[str] | None:
        """Output names. None means that only the code knows."""
        return [""]

    @property
    def stored(self) -> bool:
        """Whether the node writes a snapshot."""
        return self.always_stored or self.materialize is not False

    @property
    def explicit(self) -> bool:
        return self.rebuild == "explicit"

    def definition(self) -> dict[str, Any]:
        """The fields that decide the output."""
        return self.model_dump(mode="json", by_alias=True, exclude=COSMETIC, exclude_defaults=False)

    def problems(self) -> list[tuple[str, str]]:
        """Field and message of what can be told wrong from the definition alone."""
        return []


class LazyNode(Node, ABC):
    @abstractmethod
    def compile(self, inputs: Frames, context: Context) -> Frames:
        """Lazy plans of the outputs, by output name."""


@dataclass(frozen=True)
class Execution:
    """What a node that runs, rather than compiles, may use."""

    node: str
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
    frame: pl.DataFrame | None = None
    model: ModelManifest | None = None
    metrics: dict[str, float] = field(default_factory=dict)
    report: Report | None = None
    receipt: dict[str, Any] | None = None


class EagerNode(Node, ABC):
    always_stored: ClassVar[bool] = True

    @abstractmethod
    def run(self, execution: Execution) -> Outcome: ...
