from typing import Any, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.family import Strict
from datenstrecke.engine.ops.base import Op, identifier


class JoinWith(Strict):
    with_: str = Field(alias="with", description="The node to join")
    on: list[str] = Field(default=[], description="Key columns with the same name on both sides")
    left_on: list[str] = []
    right_on: list[str] = []
    how: Literal["inner", "left", "right", "full", "semi", "anti", "cross"] = "inner"
    suffix: str = "_right"

    def keys(self) -> dict[str, Any]:
        if self.how == "cross":
            return {}
        return {"on": self.on} if self.on else {"left_on": self.left_on, "right_on": self.right_on}


class Join(Op):
    join: JoinWith = Field(description="Adds the columns of another node")

    def references(self) -> list[str]:
        return [self.join.with_]

    def options(self) -> dict[str, Any]:
        join = self.join
        options = {**join.keys(), "how": join.how, "suffix": join.suffix, "maintain_order": "left"}
        return {**options, "coalesce": True} if join.how == "full" and join.on else options

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        return frame.join(frames[self.join.with_], **self.options())

    def export(self, context: Context) -> str:
        options = ", ".join(f"{key}={value!r}" for key, value in self.options().items())
        return f"join({identifier(self.join.with_)}, {options})"
