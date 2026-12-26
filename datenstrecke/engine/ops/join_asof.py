from typing import Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.family import Strict
from datenstrecke.engine.ops.base import Op, identifier


class AsofWith(Strict):
    with_: str = Field(alias="with", description="The node to join")
    on: str = Field(description="The time or number column to match on")
    by: list[str] = []
    strategy: Literal["backward", "forward", "nearest"] = "backward"
    tolerance: str | int | float | None = None


class JoinAsof(Op):
    join_asof: AsofWith = Field(description="Joins the nearest earlier or later row")

    def references(self) -> list[str]:
        return [self.join_asof.with_]

    def options(self) -> dict:
        join = self.join_asof
        return {"on": join.on, "by": join.by or None, "strategy": join.strategy, "tolerance": join.tolerance}

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        on = self.join_asof.on
        return frame.sort(on).join_asof(frames[self.join_asof.with_].sort(on), **self.options())

    def export(self, context: Context) -> str:
        on = self.join_asof.on
        options = ", ".join(f"{key}={value!r}" for key, value in self.options().items())
        return f"sort({on!r}).join_asof({identifier(self.join_asof.with_)}.sort({on!r}), {options})"
