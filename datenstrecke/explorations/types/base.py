import json
from abc import ABC, abstractmethod
from typing import Any, ClassVar, NamedTuple

import polars as pl
from pydantic import BaseModel

from datenstrecke.core.exceptions import DefinitionError, StepError
from datenstrecke.core.family import BaseTyped
from datenstrecke.explorations.types.choice import Choice
from datenstrecke.explorations.types.condition import Condition
from datenstrecke.explorations.types.statement import statement_run, tables_named, tables_read
from datenstrecke.runs.workspace import Workspace
from datenstrecke.snapshots.manifest import Manifest


class Found(NamedTuple):
    answer: BaseModel
    rows: pl.DataFrame | None = None
    """For an exploration that shows rows. They travel as an Arrow stream."""
    plan: pl.LazyFrame | None = None
    """For one that gives more rows than fit into memory. They are written as Parquet."""

    def values(self) -> dict[str, Any]:
        """The answer as JSON holds it, with null for what is infinite or no number."""
        return json.loads(self.answer.model_dump_json())


class BaseExploration(BaseTyped, ABC):
    """One question about the rows of a dataset, or of a query over all datasets.

    It is about what the environment holds now, as its statistics are, and reads all of it. A dataset without a
    snapshot is read in place or computed. An older snapshot of a dataset is only read when it is named.
    """

    registry: ClassVar[dict[str, Any]] = {}

    node: str = ""
    query: str = ""
    """A SELECT over the datasets, in the place of one dataset."""
    snapshot: str = ""
    """The fingerprint of a snapshot of the dataset, in the place of the current one."""
    filters: list[Condition] = []
    choices: list[Choice] = []
    """What a reader narrows it down to. It says nothing about a table without the column."""

    @abstractmethod
    def explore(self, workspace: Workspace) -> Found: ...

    def datasets(self, workspace: Workspace) -> list[str]:
        """What it may read, by the names in it. No table is opened for that."""
        return tables_named(workspace.project, self.query) if self.query else [self.node]

    def datasets_read(self, workspace: Workspace) -> list[str]:
        """What it has read, for the audit log and for whoever wants to know where a result comes from."""
        return tables_read(workspace.under(workspace.current), self.query) if self.query else [self.node]

    def frame(self, workspace: Workspace) -> pl.LazyFrame:
        workspace = workspace.under(workspace.current)
        frame = statement_run(workspace, self.query) if self.query else self.table(workspace)
        for condition in self.filters:
            frame = condition.apply(frame)
        for choice in self.choices:
            frame = choice.apply(frame)
        return frame

    def table(self, workspace: Workspace) -> pl.LazyFrame:
        self.kind_check(workspace)
        if self.snapshot:
            return workspace.store.scan(self.manifest(workspace, self.snapshot))
        return workspace.frame(self.node)

    def kind_check(self, workspace: Workspace) -> None:
        kind = workspace.project.kinds.get(self.node)
        if kind is None:
            raise DefinitionError(f"No dataset {self.node}")
        if kind != "table":
            raise StepError(f"{self.node} is of the kind {kind} and has no rows to show")

    def manifest(self, workspace: Workspace, fingerprint: str) -> Manifest:
        """Any snapshot of the dataset, as long as it is kept."""
        found = workspace.store.manifest_get(self.node, fingerprint)
        if found is None:
            raise StepError(f"The snapshot {fingerprint} of {self.node} was deleted")
        return found
