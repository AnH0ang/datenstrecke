"""Which rows of its inputs a preview reads."""

from typing import Literal

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.errors import DefinitionError, column_missing
from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.sql import expression_check, self_run


class Sample(BaseModel):
    kind: Literal["first", "last", "random", "key", "filter"] = "first"
    by: str = ""
    """For `key` the column whose values stay complete, for `filter` a Polars SQL expression."""

    def columns(self, context: Context) -> set[str]:
        """The columns that an input must have to be sampled this way."""
        match self.kind:
            case "key":
                return {self.by}
            case "filter":
                return set(pl.sql_expr(expression_check(context.render(self.by))).meta.root_names())
            case _:
                return set()

    def take(self, inputs: Frames, limit: int, context: Context) -> Frames:
        """About `limit` rows of each input. One that lacks the columns gives its first rows."""
        wanted = self.columns(context)
        known = {port: set(frame.collect_schema()) for port, frame in inputs.items()} if wanted else {}
        if wanted and not any(wanted <= columns for columns in known.values()):
            every = sorted(set().union(*known.values()))
            raise DefinitionError(column_missing(min(wanted - set(every), default=min(wanted)), every))
        return {
            port: self.cut(frame, limit, context) if wanted <= known.get(port, set()) else frame.head(limit)
            for port, frame in inputs.items()
        }

    def cut(self, frame: pl.LazyFrame, limit: int, context: Context) -> pl.LazyFrame:
        match self.kind:
            case "first":
                return frame.head(limit)
            case "last":
                return frame.tail(limit)
            case "random":
                # The same rows each time, so that a preview changes only with the steps. Only these are held in memory.
                place = pl.col("__row").hash(seed=0)
                return frame.with_row_index("__row").bottom_k(limit, by=place).sort(place).drop("__row")
            case "key":
                # In the order of the hash, inputs of different sizes agree on their first keys, so joins find them.
                place = pl.col(self.by).cast(pl.String).hash()
                return frame.filter(place <= frame.select(place.bottom_k(limit).max()).collect().item())
            case "filter":
                return self_run(frame, f"SELECT * FROM self WHERE {context.render(self.by)}").head(limit)
