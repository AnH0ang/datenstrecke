from typing import Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.family import Strict
from datenstrecke.engine.ops.base import Op


class UniqueBy(Strict):
    by: list[str] = Field(default=[], description="Key columns. Empty means all columns")
    keep: Literal["first", "last", "any", "none"] = "first"


class Unique(Op):
    unique: UniqueBy = Field(description="Keeps one row per key")

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        return frame.unique(self.unique.by or None, keep=self.unique.keep, maintain_order=True)

    def export(self, context: Context) -> str:
        return f"unique({self.unique.by or None!r}, keep={self.unique.keep!r}, maintain_order=True)"
