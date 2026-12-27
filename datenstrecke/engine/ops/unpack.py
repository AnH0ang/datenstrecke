from typing import Any

from pydantic import Field

from datenstrecke.engine.dtypes import TypeName
from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import Column
from datenstrecke.engine.ops.kit import Kit


class Unpacking(BaseSpec):
    column: Column = Field(description="A struct, or a text that holds JSON objects")
    fields: dict[str, TypeName] = Field(
        default={}, description="Field to Polars type, such as address.city: String. A struct needs none"
    )
    prefix: str = Field(default="", description="How the names of the new columns start")


class Unpack(BaseBuiltOp):
    unpack: Unpacking = Field(description="Turns the fields of JSON objects into columns")

    def build(self, kit: Kit) -> Any:
        spec = self.unpack
        return kit.lf.pipe(kit.ds.unpack, spec.column, spec.fields, prefix=spec.prefix)
