from typing import Annotated

import polars as pl
from pydantic import Field

from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.ops.base import Op


class WithColumns(Op):
    with_columns: Annotated[
        dict[str, str], Field(min_length=1, description="Name to expression. Adds or replaces columns")
    ]

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        # Computed beside the original columns first, so that expressions read the old values.
        names = list(self.with_columns)
        computed = ", ".join(f'({context.render(self.with_columns[n])}) AS "__new_{i}"' for i, n in enumerate(names))
        return (
            frame.sql(f"SELECT *, {computed} FROM self")
            .with_columns(pl.col(f"__new_{i}").alias(name) for i, name in enumerate(names))
            .drop([f"__new_{i}" for i in range(len(names))])
        )

    def export(self, context: Context) -> str:
        lines = [
            f"        pl.sql_expr({context.render(expression)!r}).alias({name!r}),"
            for name, expression in self.with_columns.items()
        ]
        return "with_columns(\n" + "\n".join(lines) + "\n    )"
