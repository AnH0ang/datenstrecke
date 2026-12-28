from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, ClassVar

import polars as pl
from polars.exceptions import PolarsError
from pydantic import Field

from datenstrecke.engine.dtypes import type_parse
from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.family import BaseTyped
from datenstrecke.engine.learning.model import Model
from datenstrecke.engine.plan import plan_create
from datenstrecke.engine.workspace import Workspace


class BaseQuestion(BaseTyped, ABC):
    """A question about one snapshot. The server names the snapshot, because it need not be the current one."""

    registry: ClassVar[dict[str, Any]] = {}

    node: str
    fingerprint: str

    @abstractmethod
    def answer(self, workspace: Workspace) -> dict[str, Any]: ...


class BaseTrial(BaseQuestion, ABC):
    """A question about a row that somebody typed."""

    row: dict[str, bool | float | str | None] = Field(
        description="A value for each feature. One that is missing is empty"
    )
    threshold: float | None = Field(default=None, gt=0, lt=1)

    def frame(self, model: Model) -> pl.DataFrame:
        """The row in the types that the model learned from."""
        columns = []
        for name in model.features:
            kind, value = type_parse(model.schema.get(name, "String")), self.row.get(name)
            try:
                if kind.is_temporal():
                    # Somebody types the time of the place, so a time zone does not move it.
                    moment = datetime.fromisoformat(value) if isinstance(value, str) else None
                    typed = pl.Series(name, [moment], dtype=pl.Datetime("us"))
                    columns.append(typed.cast(pl.Date) if kind == pl.Date else typed)
                    continue
                # Whole numbers arrive as text or as 3.0, so they pass through a number first.
                read = pl.Series(name, [value], strict=False)
                columns.append(read.cast(pl.Float64).cast(kind) if kind.is_numeric() else read.cast(kind))
            except (PolarsError, ValueError) as error:
                raise DefinitionError(f"{value} is no value for {name}, which is {kind}", field=name) from error
        return pl.DataFrame(columns)


def rows_open(workspace: Workspace, dataset: str, fingerprint: str) -> pl.DataFrame | None:
    """The very rows of a snapshot. None when they are gone."""
    found = workspace.store.manifest_get(dataset, fingerprint)
    if found and found.output:
        return workspace.store.scan(found).collect()
    if dataset not in workspace.project.datasets:
        return None
    planned = plan_create(workspace, [dataset]).fingerprints()
    # A dataset without a snapshot is computed again, as long as it would still be the same.
    return workspace.under(planned).frame(dataset).collect() if planned.get(dataset) == fingerprint else None


def model_open(workspace: Workspace, node: str, fingerprint: str) -> Model:
    manifest = workspace.store.manifest_get(node, fingerprint)
    if manifest is None or manifest.model is None:
        raise StepError(f"This version of {node} is not there any more")
    return workspace.tracker.model_load(manifest.model, manifest.metrics, workspace.store.sample_get(manifest))
