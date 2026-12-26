import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.family import Strict
from datenstrecke.engine.ops.base import Columns, Op


class Unpivoting(Strict):
    on: Columns = Field(description="Columns that become rows")
    index: list[str] = []
    variable_name: str = "variable"
    value_name: str = "value"


class Unpivot(Op):
    unpivot: Unpivoting = Field(description="Turns columns into rows")

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        return frame.unpivot(**self.unpivot.model_dump())

    def export(self, context: Context) -> str:
        return "unpivot(" + ", ".join(f"{k}={v!r}" for k, v in self.unpivot.model_dump().items()) + ")"
