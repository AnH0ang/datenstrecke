from typing import Literal

import polars as pl
from pydantic import Field

from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.family import BaseSpec
from datenstrecke.core.messages import column_missing
from datenstrecke.explorations.types.answer import finite
from datenstrecke.explorations.types.drawing import numbers_only


class Total(BaseSpec):
    """A number below a column of a table, taken of all its rows."""

    column: str = Field(description="The column that it is about")
    measure: Literal["sum", "mean", "median", "min", "max", "count", "distinct"] = Field(
        default="sum", description="What is taken of the column"
    )

    def expression(self, schema: pl.Schema, field: str) -> pl.Expr:
        """What is missing is left out. A column in which everything is missing has no total, and not 0."""
        if self.column not in schema:
            raise DefinitionError(column_missing(self.column, schema), field=field)
        column = pl.col(self.column)
        match self.measure:
            case "count":
                return finite(pl.len())
            case "distinct":
                return finite(column.n_unique())
            case _:
                numbers_only(schema, self.column, f"The {self.measure}", field=field)
                number = column.cast(pl.Float64).fill_nan(None)
                return finite(pl.when(number.count() > 0).then(getattr(number, self.measure)()))
