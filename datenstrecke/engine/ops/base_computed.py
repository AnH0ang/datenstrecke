from abc import ABC, abstractmethod

import polars as pl

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.functions import with_sql
from datenstrecke.engine.ops.base import BaseOp


class BaseComputedOp(BaseOp, ABC):
    """An op that adds columns, or replaces them, and can say each one in SQL."""

    @abstractmethod
    def computed(self, context: Context) -> dict[str, str]:
        """The columns with their SQL."""

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        return with_sql(frame, self.computed(context))

    def export(self, context: Context) -> str:
        columns = [f"        {name!r}: {sql!r},\n" for name, sql in self.computed(context).items()]
        return f"pipe(ds.with_sql, {{\n{''.join(columns)}    }})"
