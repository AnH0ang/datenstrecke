from typing import Any, Literal, override

import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseOp, options_show


class AsofKeys(BaseSpec):
    on: str = Field(description="The time or number column to match on")
    by: list[str] = []
    strategy: Literal["backward", "forward", "nearest"] = "backward"
    tolerance: str | int | float | None = None


class AsofWith(AsofKeys):
    with_: str = Field(alias="with", description="The input to join, by its port")


class JoinAsof(BaseOp):
    join_asof: AsofWith = Field(description="Joins the nearest earlier or later row")

    @override
    def ports(self) -> list[str]:
        return [self.join_asof.with_]

    def options(self) -> dict[str, Any]:
        join = self.join_asof
        return {"on": join.on, "by": join.by or None, "strategy": join.strategy, "tolerance": join.tolerance}

    @override
    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        on = self.join_asof.on
        # Both sides are sorted here. Polars cannot see that within groups, and would warn on every build.
        return frame.sort(on).join_asof(frames[self.join_asof.with_].sort(on), check_sortedness=False, **self.options())

    @override
    def export(self, context: Context) -> str:
        on = self.join_asof.on
        return f"sort({on!r}).join_asof({self.join_asof.with_}.sort({on!r}), {options_show(self.options())})"
