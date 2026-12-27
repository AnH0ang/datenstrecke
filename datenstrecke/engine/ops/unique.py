from typing import Any, Literal

from pydantic import Field

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseOp


class UniqueBy(BaseSpec):
    by: list[str] = Field(default=[], description="Key columns. Empty means all columns")
    keep: Literal["first", "last", "any", "none"] = "first"


class Unique(BaseOp):
    unique: UniqueBy = Field(description="Keeps one row per key")

    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        return [self.unique.by or None], {"keep": self.unique.keep, "maintain_order": True}
