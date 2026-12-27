from abc import ABC, abstractmethod
from typing import Any, ClassVar

import polars as pl
from polars.exceptions import PolarsError
from pydantic import Field

from datenstrecke.engine.dtypes import type_parse
from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.family import BaseTyped
from datenstrecke.engine.learning.model import Model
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
                # Whole numbers arrive as text or as 3.0, so they pass through a number first.
                read = pl.Series(name, [value], strict=False)
                columns.append(read.cast(pl.Float64).cast(kind) if kind.is_numeric() else read.cast(kind))
            except PolarsError as error:
                raise DefinitionError(f"{value} is no value for {name}, which is {kind}", field=name) from error
        return pl.DataFrame(columns)


def model_open(workspace: Workspace, node: str, fingerprint: str) -> Model:
    manifest = workspace.store.manifest_get(node, fingerprint)
    if manifest is None or manifest.model is None:
        raise StepError(f"This version of {node} is not there any more")
    return workspace.tracker.model_load(manifest.model, manifest.metrics, workspace.store.sample_get(manifest))
