from typing import Annotated

import polars as pl
from pydantic import Field

from datenstrecke.engine.dtypes import TypeName, type_parse
from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.ops.base import Op


class Cast(Op):
    cast: Annotated[dict[str, TypeName], Field(min_length=1, description="Column to Polars type")]

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        return frame.cast({column: type_parse(name) for column, name in self.cast.items()})

    def export(self, context: Context) -> str:
        return "cast({" + ", ".join(f"{column!r}: pl.{name}" for column, name in self.cast.items()) + "})"
