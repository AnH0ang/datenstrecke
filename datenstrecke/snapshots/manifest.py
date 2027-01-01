"""What is written down about one snapshot of a dataset."""

from datetime import UTC, datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, Field

from datenstrecke.connections.types.reading import FileCount
from datenstrecke.core.family import unset
from datenstrecke.core.kinds import Kind
from datenstrecke.learning.model import ModelManifest
from datenstrecke.learning.report import Report
from datenstrecke.snapshots.statistics import ColumnStats


class Output(BaseModel):
    file: str
    rows: int
    size: int
    columns: list[ColumnStats]


class Parts(BaseModel):
    """What a fingerprint is made of, kept so that a stale step can say what changed. Inputs are datasets."""

    definition: str = ""
    variables: dict[str, str] = {}
    inputs: dict[str, str] = {}
    source: str = ""
    code: str = ""
    lock: str = ""
    rebuilt: str = Field(default="", exclude_if=unset)
    """When the step was built once more although nothing else had changed. The new rows are a snapshot of their own,
    because checks, approvals and other environments count on the ones from before."""


class Manifest(BaseModel):
    """One snapshot of a dataset."""

    node: str
    # Snapshots from before datasets had this name call a table `dataset`.
    kind: Annotated[Kind, BeforeValidator(lambda kind: "table" if kind == "dataset" else kind)] = "table"
    transform: str = ""
    """What wrote it. Empty for a dataset that was read from its connection."""
    type: str
    """The type of the transform, or `input`."""
    fingerprint: str
    parts: Parts
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    duration: float = 0
    peak_memory: int | None = None
    commit: str = ""
    run_date: str = ""
    output: Output | None = None
    """The rows. A model has none."""
    model: ModelManifest | None = None
    metrics: dict[str, float] = {}
    report: Report | None = None
    files: FileCount | None = Field(default=None, exclude_if=unset)
    """What was read and what was kept. Only a dataset that reads the changed files has it."""

    @property
    def rows(self) -> int | None:
        return self.output.rows if self.output else None
