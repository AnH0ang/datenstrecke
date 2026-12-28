from typing import Annotated, Any, Literal, Self

from pydantic import Field, model_validator

from datenstrecke.engine.family import BaseSpec, unset
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import Column
from datenstrecke.engine.ops.kit import Kit


class Stepped(BaseSpec):
    """What becomes of one column when its rows are brought to regular steps."""

    aggregate: Literal["sum", "mean", "min", "max", "first", "last", "count"] = Field(
        description="How several rows of a step become one"
    )
    fill: Literal["zero", "forward", "backward", "linear"] | None = Field(
        default=None, exclude_if=unset, description="What a step without a value gets. Without it, it stays empty"
    )


class Resampling(BaseSpec):
    column: Column = Field(description="The date or the time that says which step a row belongs to")
    every: Literal["minute", "hour", "day", "week", "month", "quarter", "year"] = "day"
    by: list[Column] = Field(default=[], description="Columns that form a group. Each one gets steps of its own")
    values: Annotated[dict[str, Stepped], Field(min_length=1, description="Column to what becomes of it")]

    @model_validator(mode="after")
    def apart(self) -> Self:
        if twice := {self.column, *self.by} & set(self.values):
            raise ValueError(f"{', '.join(sorted(twice))} says which step a row belongs to, so it can't be a value")
        return self


class Resample(BaseBuiltOp):
    resample: Resampling = Field(description="Gives one row for each hour, day or month, without gaps")

    def build(self, kit: Kit) -> Any:
        spec = self.resample
        values = {name: how.model_dump() for name, how in spec.values.items()}
        return kit.lf.pipe(kit.ds.resample, spec.column, every=spec.every, by=spec.by, values=values)
