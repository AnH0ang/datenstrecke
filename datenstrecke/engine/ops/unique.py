from typing import Any, Literal

from pydantic import Field

from datenstrecke.engine.family import BaseSpec, unset
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import NewColumn
from datenstrecke.engine.ops.kit import Kit


class UniqueBy(BaseSpec):
    by: list[str] = Field(default=[], description="Key columns. Empty means all columns")
    keep: Literal["first", "last", "any", "none"] = "first"
    count: NewColumn | None = Field(
        default=None, exclude_if=unset, description="A new column with the number of rows that had the key"
    )


class Unique(BaseBuiltOp):
    unique: UniqueBy = Field(description="Keeps one row per key")

    def build(self, kit: Kit) -> Any:
        spec, rows, pl = self.unique, kit.lf, kit.pl
        if spec.count:
            rows = rows.with_columns(pl.len().over(spec.by or pl.struct(pl.all())).alias(spec.count))
        return rows.unique(spec.by or None, keep=spec.keep, maintain_order=True)
