from typing import Annotated, Any, Literal, override

from pydantic import Field

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import Column, InputPort, NewColumn, OtherColumn
from datenstrecke.engine.ops.kit import Kit


class FuzzyKeys(BaseSpec):
    on: Column = Field(description="The text here")
    to: OtherColumn = Field(description="The text there")
    by: list[Column] = Field(default=[], description="Columns that must be equal on both sides")
    threshold: Annotated[float, Field(gt=0, le=1)] = Field(
        default=0.5, description="The least similarity of a match, from 0 to 1, which is the same text"
    )
    keep: Literal["best", "all"] = Field(default="best", description="Only the most similar text, or all of them")
    how: Literal["left", "inner"] = Field(default="left", description="left also keeps rows without a match")
    into: NewColumn = Field(default="similarity", description="The column that gets the similarity")
    suffix: str = "_right"


class FuzzyWith(FuzzyKeys):
    with_: InputPort = Field(alias="with", description="The input to join, by its port")


class JoinFuzzy(BaseBuiltOp):
    join_fuzzy: FuzzyWith = Field(description="Joins texts that are written alike, such as names with typing errors")

    @override
    def ports(self) -> list[str]:
        return [self.join_fuzzy.with_]

    def build(self, kit: Kit) -> Any:
        spec = self.join_fuzzy
        options = {name: value for name, value in spec if name != "with_"}
        return kit.lf.pipe(kit.ds.join_fuzzy, kit.inputs[spec.with_], **options)
