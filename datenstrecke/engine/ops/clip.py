from typing import Any, Self

from pydantic import Field, model_validator

from datenstrecke.engine.ops.base_columns import BaseChange, BaseColumnsOp
from datenstrecke.engine.ops.kit import Kit


class Clipping(BaseChange):
    min: float | None = Field(default=None, description="Smaller values become this one")
    max: float | None = Field(default=None, description="Larger values become this one")

    @model_validator(mode="after")
    def bounded(self) -> Self:
        if self.min is None and self.max is None:
            raise ValueError("Give min, max or both")
        return self


class Clip(BaseColumnsOp):
    clip: Clipping = Field(description="Keeps numbers within bounds")

    def change(self, column: Any, kit: Kit) -> Any:
        return column.clip(self.clip.min, self.clip.max)
