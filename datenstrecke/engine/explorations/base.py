import json
from abc import ABC, abstractmethod
from typing import Any, ClassVar, NamedTuple

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.explorations.condition import Condition
from datenstrecke.engine.explorations.statement import statement_run, tables_named
from datenstrecke.engine.family import BaseTyped
from datenstrecke.engine.store import Manifest
from datenstrecke.engine.workspace import Workspace


class Found(NamedTuple):
    answer: BaseModel
    rows: pl.DataFrame | None = None
    """For an exploration that shows rows. They travel as an Arrow stream."""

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

    @abstractmethod
    def explore(self, workspace: Workspace) -> Found: ...

    def datasets(self, workspace: Workspace) -> list[str]:
        """What it reads, for the audit log."""
        return tables_named(workspace, self.query) if self.query else [self.node]

    def frame(self, workspace: Workspace) -> pl.LazyFrame:
        workspace = workspace.under(workspace.current)
        frame = statement_run(workspace, self.query) if self.query else self.table(workspace)
        for condition in self.filters:
            frame = condition.apply(frame)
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


def numbers_only(schema: pl.Schema, column: str, use: str) -> None:
    """Refuse a column that is not made of numbers. True and false count as 1 and 0."""
    dtype = schema[column]
    if not (dtype.is_numeric() or dtype == pl.Boolean):
        raise DefinitionError(f"{use} needs numbers, and {column} is of the type {dtype}")
