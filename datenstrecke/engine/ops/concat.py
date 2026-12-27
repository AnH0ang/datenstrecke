from typing import Literal, override

import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseOp
from datenstrecke.engine.ops.fields import Columns


class Appending(BaseSpec):
    how: Literal["vertical", "vertical_relaxed", "diagonal", "diagonal_relaxed"] = Field(
        default="vertical", description="diagonal keeps columns that only one side has. relaxed finds a common type"
    )


class ConcatWith(Appending):
    with_: Columns = Field(alias="with", description="The inputs to append, by their ports")


class Concat(BaseOp):
    concat: ConcatWith = Field(description="Appends the rows of other inputs")

    @override
    def ports(self) -> list[str]:
        return self.concat.with_

    @override
    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        return pl.concat([frame, *(frames[port] for port in self.concat.with_)], how=self.concat.how)

    @override
    def export(self, context: Context) -> str:
        return f"pipe(lambda lf: pl.concat([lf, {', '.join(self.concat.with_)}], how={self.concat.how!r}))"
