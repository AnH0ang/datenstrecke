from typing import Any, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseOp, options_show


class JoinWith(BaseSpec):
    with_: str = Field(alias="with", description="The input to join, by its port")
    on: list[str] = Field(default=[], description="Key columns with the same name on both sides")
    left_on: list[str] = []
    right_on: list[str] = []
    how: Literal["inner", "left", "right", "full", "semi", "anti", "cross"] = "inner"
    suffix: str = "_right"


class Join(BaseOp):
    join: JoinWith = Field(description="Adds the columns of another input")

    def ports(self) -> list[str]:
        return [self.join.with_]

    def options(self) -> dict[str, Any]:
        join = self.join
        options: dict[str, Any] = {"how": join.how, "suffix": join.suffix, "maintain_order": "left"}
        if join.how == "cross":
            return options
        if not join.on:
            return {"left_on": join.left_on, "right_on": join.right_on, **options}
        return {"on": join.on, **options, **({"coalesce": True} if join.how == "full" else {})}

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        return frame.join(frames[self.join.with_], **self.options())

    def export(self, context: Context) -> str:
        return f"join({self.join.with_}, {options_show(self.options())})"
