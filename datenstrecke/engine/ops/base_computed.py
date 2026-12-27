from abc import ABC, abstractmethod
from typing import override

import polars as pl

from datenstrecke.engine.expressions import Context, Frames, quoted
from datenstrecke.engine.ops.base import BaseOp, expressions_show


class BaseComputedOp(BaseOp, ABC):
    """An op that adds columns, or replaces them, and can say each one in SQL."""

    @abstractmethod
    def computed(self, context: Context) -> dict[str, str]:
        """The columns with their SQL."""

    @override
    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        # Computed beside the original columns first, so that expressions read the old values.
        columns = self.computed(context)
        new = {f"__new_{index}": name for index, name in enumerate(columns)}
        computed = [f"({columns[name]}) AS {quoted(key)}" for key, name in new.items()]
        return (
            frame.sql(f"SELECT *, {', '.join(computed)} FROM self")
            .with_columns(pl.col(key).alias(name) for key, name in new.items())
            .drop(list(new))
        )

    @override
    def export(self, context: Context) -> str:
        return f"with_columns({expressions_show(self.computed(context))})"
