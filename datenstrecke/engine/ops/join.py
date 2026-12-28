from typing import Annotated, Any, Literal, Self

from pydantic import Field, model_validator

from datenstrecke.engine.family import BaseSpec, unset
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import Column, OtherColumn, OutputPort
from datenstrecke.engine.ops.kit import Kit

MATCHED = ("inner", "left", "semi", "anti")
"""The kinds of join that know more conditions than equal keys."""


class Matching(BaseSpec):
    """What must be true of two rows besides equal keys."""

    column: Column = Field(description="The column here")
    is_: Literal["less", "at_most", "greater", "at_least", "between", "within"] = Field(
        alias="is", description="How it compares with the other side"
    )
    to: OtherColumn | Annotated[list[OtherColumn], Field(min_length=2, max_length=2)] = Field(
        description="The column there. between takes two of them, the lowest value and the highest one"
    )
    tolerance: str | int | float | None = Field(
        default=None, description="For within: how far apart the two may be, such as 2d or 1h for times, or a number"
    )

    @model_validator(mode="after")
    def complete(self) -> Self:
        if not all([self.column, *(self.to if isinstance(self.to, list) else [self.to])]):
            raise ValueError("A condition needs a column here and one there")
        if isinstance(self.to, list) != (self.is_ == "between"):
            raise ValueError("between needs two columns in to, and any other comparison one")
        if self.is_ == "within" and self.tolerance in (None, ""):
            raise ValueError("within needs a tolerance, such as 2d or 1h for times, or a number")
        if self.is_ != "within" and self.tolerance is not None:
            raise ValueError("tolerance only means something together with within")
        return self


class JoinKeys(BaseSpec):
    on: list[str] = Field(default=[], description="Key columns with the same name on both sides")
    left_on: list[str] = []
    right_on: list[str] = []
    where: list[Matching] = Field(
        default=[], exclude_if=unset, description="More conditions for a match, such as a time within a period"
    )
    how: Literal["inner", "left", "right", "full", "semi", "anti", "cross"] = "inner"
    suffix: str = "_right"

    @model_validator(mode="after")
    def matched(self) -> Self:
        if self.where and self.how not in MATCHED:
            raise ValueError(f"where works with {', '.join(MATCHED)}, and not with {self.how}")
        return self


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

    def ports(self) -> list[str]:
        return [self.join.with_]

    def outputs(self) -> list[str]:
        return [port for port in (self.join.unmatched, self.join.unmatched_with) if port]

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
        if self.join.where:
            return self.compared(kit, how=self.join.how, suffix=self.join.suffix)
        return kit.lf.join(kit.inputs[self.join.with_], **self.options())

    def compared(self, kit: Kit, **options: Any) -> Any:
        join = self.join
        keys = {"left_on": join.on or join.left_on, "right_on": join.on or join.right_on}
        where = [item.model_dump(by_alias=True, exclude_none=True) for item in join.where]
        return kit.lf.pipe(kit.ds.join_where, kit.inputs[join.with_], **keys, where=where, **options)

    def others(self, kit: Kit) -> dict[str, Any]:
        join, other = self.join, kit.inputs[self.join.with_]
        if join.where:
            lost = {join.unmatched: "anti", join.unmatched_with: "anti_other"}
            return {port: self.compared(kit, how=how) for port, how in lost.items() if port}
        here, there = join.on or join.left_on, join.on or join.right_on
        found = {
            join.unmatched: lambda: kit.lf.join(other, left_on=here, right_on=there, how="anti"),
            join.unmatched_with: lambda: other.join(kit.lf, left_on=there, right_on=here, how="anti"),
        }
        return {port: rows() for port, rows in found.items() if port}
