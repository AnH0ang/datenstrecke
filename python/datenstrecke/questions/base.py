from abc import ABC, abstractmethod
from typing import Any, ClassVar

import polars as pl
from polars.exceptions import PolarsError
from pydantic import Field

from datenstrecke.dtypes import type_parse
from datenstrecke.errand import Errand
from datenstrecke.errors import DefinitionError
from datenstrecke.learning.model import Model
from datenstrecke.spec import BaseTyped


class BaseQuestion(BaseTyped, ABC):
    """A question about one version of a model. The engine sends that version, and the rows that it is about."""

    registry: ClassVar[dict[str, Any]] = {}

    @abstractmethod
    def answer(self, errand: Errand) -> Any:
        """Something that JSON can hold."""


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
