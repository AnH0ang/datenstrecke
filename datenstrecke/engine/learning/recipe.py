from collections.abc import Mapping
from typing import Any, Literal, Self

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.learning.balance import Balance
from datenstrecke.engine.learning.calibration import Calibration
from datenstrecke.engine.learning.columns import Column, Preparation, columns_of, matrix
from datenstrecke.engine.learning.monotonic import Direction
from datenstrecke.engine.learning.validation import Validation

type Ensemble = Literal["blend", "stack"]
type Selection = int | Literal["useful"]


class Member(BaseModel):
    """One estimator of a model."""

    name: str
    estimator: str
    """The import path of its class, or `module:function` for a function of the project that fits it."""
    params: dict[str, Any] = {}
    fixed: dict[str, Any] = {}
    """Arguments that nobody chose: the seed, and no messages while it learns."""


class Recipe(BaseModel):
    """Everything that decides a model besides its rows. A version keeps it, and its notebook is written from it."""

    target: str
    """Empty for a model that learns without one."""
    features: list[str]
    members: list[Member]
    ensemble: Ensemble | None = None
    """How several members become one model."""
    prepare: dict[str, Preparation] = {}
    select: Selection | None = None
    early_stopping: int | None = None
    weight: str | None = None
    balance: Balance | None = None
    monotonic: dict[str, Direction] = {}
    calibrate: Calibration | None = None
    validation: Validation = Validation(holdout=0.2)
    seed: int = 0

    @property
    def name(self) -> str:
        return self.ensemble or self.members[0].name

    @property
    def params(self) -> dict[str, Any]:
        """The arguments of the estimator. Those of an ensemble carry the name of their member."""
        if not self.ensemble:
            return self.members[0].params
        return {f"{member.name}.{name}": value for member in self.members for name, value in member.params.items()}

    def columns(self, types: Mapping[str, pl.DataType]) -> list[Column]:
        """The features with how each is prepared."""
        return columns_of(self.features, types, self.prepare)

    def matrix(self, rows: pl.DataFrame) -> pl.DataFrame:
        """The features in the types that the preparation takes."""
        return matrix(rows, self.features)

    def tuned(self, params: dict[str, Any]) -> Self:
        """The recipe of one estimator with some other arguments."""
        member = self.members[0]
        changed = member.model_copy(update={"params": {**member.params, **params}})
        return self.model_copy(update={"members": [changed]})
