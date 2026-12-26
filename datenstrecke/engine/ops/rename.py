from typing import Annotated

import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.ops.base import Op


class Rename(Op):
    rename: Annotated[dict[str, str], Field(min_length=1, description="Old name to new name")]

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        return frame.rename(self.rename)

    def export(self, context: Context) -> str:
        return f"rename({self.rename!r})"
