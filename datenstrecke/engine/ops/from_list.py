from typing import Any, Literal, Self

from pydantic import Field, model_validator

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import Column, NewColumn
from datenstrecke.engine.ops.kit import Kit


class Listed(BaseSpec):
    column: Column = Field(description="The column with the lists")
    take: Literal["length", "text", "first", "last", "contains", "sorted"] = Field(description="What each list becomes")
    separator: str = Field(default=", ", description="What stands between the items of the text")
    value: bool | int | float | str | None = Field(default=None, description="The item to look for")
    descending: bool = Field(default=False, description="The largest item comes first")
    into: NewColumn | None = Field(default=None, description="A new column for the result. Without it, column changes")

    @model_validator(mode="after")
    def complete(self) -> Self:
        if self.take == "contains" and self.value is None:
            raise ValueError("contains needs a value, the item to look for")
        if self.take != "contains" and self.value is not None:
            raise ValueError("value only means something together with contains")
        return self


class FromList(BaseBuiltOp):
    from_list: Listed = Field(description="Takes the length, the first item or a text from a list, or sorts it")

    def build(self, kit: Kit) -> Any:
        spec = self.from_list
        items = kit.pl.col(spec.column).list
        match spec.take:
            case "length":
                found = items.len()
            case "text":
                found = items.eval(kit.pl.element().cast(kit.pl.String)).list.join(spec.separator)
            case "contains":
                found = items.contains(spec.value)
            case "sorted":
                found = items.sort(descending=spec.descending, nulls_last=True)
            case _:
                found = getattr(items, spec.take)()
        return kit.lf.with_columns(found.alias(spec.into or spec.column))
