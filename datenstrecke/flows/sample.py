"""Which rows of its inputs a preview reads."""

from typing import Literal

import polars as pl
from polars.exceptions import PolarsError
from pydantic import BaseModel

from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.expressions import Context, Frames
from datenstrecke.core.messages import column_lacking, column_missing


class Sample(BaseModel):
    kind: Literal["first", "last", "random", "key", "filter"] = "first"
    by: str = ""
    """For `key` the column whose values stay complete, for `filter` a Polars SQL expression."""

    def lacking(self, frame: pl.LazyFrame, context: Context) -> str:
        """A column that an input must have to be sampled this way, and that it does not have."""
        if self.kind == "key":
            return "" if self.by in frame.collect_schema() else self.by
        if self.kind == "filter":
            try:
                self.cut(frame, 1, context).collect_schema()
            except PolarsError as error:
                if name := column_lacking(error):
                    return name
                raise
        return ""

    def take(self, inputs: Frames, limit: int, context: Context) -> Frames:
        """About `limit` rows of each input. One that lacks the columns gives its first rows."""
        lacking = {port: self.lacking(frame, context) for port, frame in inputs.items()}
        if inputs and all(lacking.values()):
            every = {name for frame in inputs.values() for name in frame.collect_schema()}
            # No input may have all of the columns, although each one is in some input.
            name = next((name for name in lacking.values() if name not in every), min(lacking.values()))
            raise DefinitionError(column_missing(name, sorted(every)))
        return {
            port: frame.head(limit) if lacking[port] else self.cut(frame, limit, context)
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
                return frame.sql(f"SELECT * FROM self WHERE {context.render(self.by)}").head(limit)
