from typing import Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.family import Strict
from datenstrecke.engine.ops.base import Columns, Op, identifier


class ConcatWith(Strict):
    with_: Columns = Field(alias="with", description="The nodes to append")
    how: Literal["vertical", "vertical_relaxed", "diagonal", "diagonal_relaxed"] = "vertical"


class Concat(Op):
    concat: ConcatWith = Field(description="Appends the rows of other nodes")

    def references(self) -> list[str]:
        return list(self.concat.with_)

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        return pl.concat([frame, *(frames[name] for name in self.concat.with_)], how=self.concat.how)

    def export(self, context: Context) -> str:
        others = ", ".join(identifier(name) for name in self.concat.with_)
        return f"pipe(lambda lf: pl.concat([lf, {others}], how={self.concat.how!r}))"
