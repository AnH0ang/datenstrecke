from typing import Any, Literal, override

from pydantic import Field

from datenstrecke.engine.family import BaseSpec, unset
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import OutputPort
from datenstrecke.engine.ops.kit import Kit


class JoinKeys(BaseSpec):
    on: list[str] = Field(default=[], description="Key columns with the same name on both sides")
    left_on: list[str] = []
    right_on: list[str] = []
    how: Literal["inner", "left", "right", "full", "semi", "anti", "cross"] = "inner"
    suffix: str = "_right"


class JoinWith(JoinKeys):
    with_: str = Field(alias="with", description="The input to join, by its port")
    unmatched: OutputPort | None = Field(
        default=None, exclude_if=unset, description="An output that gets the rows from here without a match"
    )
    unmatched_with: OutputPort | None = Field(
        default=None, exclude_if=unset, description="An output that gets the rows of the other input without a match"
    )


class Join(BaseBuiltOp):
    join: JoinWith = Field(description="Adds the columns of another input")

    @override
    def ports(self) -> list[str]:
        return [self.join.with_]

    @override
    def outputs(self) -> list[str]:
        return [port for port in (self.join.unmatched, self.join.unmatched_with) if port]

    @override
    def shapes(self, kit: Kit) -> dict[str, Any]:
        other = {port: kit.inputs[self.join.with_] for port in [self.join.unmatched_with] if port}
        return {**super().shapes(kit), **other}

    def options(self) -> dict[str, Any]:
        join = self.join
        options: dict[str, Any] = {"how": join.how, "suffix": join.suffix, "maintain_order": "left"}
        if join.how == "cross":
            return options
        if not join.on:
            return {"left_on": join.left_on, "right_on": join.right_on, **options}
        return {"on": join.on, **options, **({"coalesce": True} if join.how == "full" else {})}

    def build(self, kit: Kit) -> Any:
        return kit.lf.join(kit.inputs[self.join.with_], **self.options())

    @override
    def others(self, kit: Kit) -> dict[str, Any]:
        join, other = self.join, kit.inputs[self.join.with_]
        here, there = join.on or join.left_on, join.on or join.right_on
        found = {
            join.unmatched: lambda: kit.lf.join(other, left_on=here, right_on=there, how="anti"),
            join.unmatched_with: lambda: other.join(kit.lf, left_on=there, right_on=here, how="anti"),
        }
        return {port: rows() for port, rows in found.items() if port}
