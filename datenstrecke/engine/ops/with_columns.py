from typing import Annotated

import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.ops.base import BaseOp, expressions_show


class WithColumns(BaseOp):
    with_columns: Annotated[
        dict[str, str], Field(min_length=1, description="Name to expression. Adds or replaces columns")
    ]

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        # Computed beside the original columns first, so that expressions read the old values.
        new = {f"__new_{index}": name for index, name in enumerate(self.with_columns)}
        computed = [f'({context.render(self.with_columns[name])}) AS "{key}"' for key, name in new.items()]
        return (
            frame.sql(f"SELECT *, {', '.join(computed)} FROM self")
            .with_columns(pl.col(key).alias(name) for key, name in new.items())
            .drop(list(new))
        )

    def export(self, context: Context) -> str:
        return f"with_columns({expressions_show(self.with_columns, context)})"

    def expressions(self) -> dict[str, str]:
        return self.with_columns
