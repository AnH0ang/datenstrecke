from typing import Annotated, Any, Self

from pydantic import Field, PositiveInt, model_validator

from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.ops.base import BaseBuiltOp
from datenstrecke.engine.ops.fields import Column
from datenstrecke.engine.ops.kit import Kit


class Sampling(BaseSpec):
    rows: PositiveInt | None = Field(default=None, description="How many rows to keep, of each group if there are some")
    fraction: Annotated[float, Field(gt=0, le=1)] | None = Field(
        default=None, description="In the place of rows: the share to keep, such as 0.1"
    )
    by: list[Column] = Field(default=[], description="Takes the sample from each group of these columns")
    seed: int = Field(default=0, description="Another number gives another sample")

    @model_validator(mode="after")
    def one_size(self) -> Self:
        if (self.rows is None) == (self.fraction is None):
            raise ValueError("Give either rows or fraction")
        return self


class Sample(BaseBuiltOp):
    sample: Sampling = Field(description="Keeps some rows, chosen at random. Every build chooses the same ones")

    def build(self, kit: Kit) -> Any:
        size = {name: value for name, value in self.sample if value is not None}
        return kit.lf.pipe(kit.ds.sample, **size)
