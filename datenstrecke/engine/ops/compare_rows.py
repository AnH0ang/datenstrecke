from typing import Any, Literal

from pydantic import Field

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import InputPort
from datenstrecke.engine.ops.kit import Kit


class Comparing(BaseSpec):
    keep: Literal["both", "only_here"] = Field(
        default="both", description="The rows that both tables have, or the ones that the other table lacks"
    )


class CompareWith(Comparing):
    with_: InputPort = Field(alias="with", description="The input to compare with, by its port")


class CompareRows(BaseBuiltOp):
    compare_rows: CompareWith = Field(description="Keeps the rows that another input has too, or that it lacks")

    def ports(self) -> list[str]:
        return [self.compare_rows.with_]

    def build(self, kit: Kit) -> Any:
        spec = self.compare_rows
        return kit.lf.pipe(kit.ds.compare_rows, kit.inputs[spec.with_], keep=spec.keep)
