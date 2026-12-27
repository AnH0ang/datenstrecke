from abc import ABC
from typing import Annotated, Any, ClassVar

import polars as pl
from pydantic import Field

from datenstrecke.engine.color import Color
from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.family import BaseKeyed

Columns = Annotated[list[str], Field(min_length=1)]


def options_show(options: dict[str, Any]) -> str:
    return ", ".join(f"{name}={value!r}" for name, value in options.items())


def expressions_show(expressions: dict[str, str], context: Context) -> str:
    lines = [f"        pl.sql_expr({context.render(sql)!r}).alias({name!r}),\n" for name, sql in expressions.items()]
    return f"\n{''.join(lines)}    "


class BaseOp(BaseKeyed, ABC):
    """One step of a query.

    Most ops are one call of the LazyFrame method that has their name. They only say with which arguments.
    Any other op says itself how it is applied and how it reads as code.
    """

    registry: ClassVar[dict[str, Any]] = {}
    shared: ClassVar[set[str]] = {"enabled", "comment", "color", "group"}

    enabled: bool = Field(default=True, description="false leaves the step out, as if it were not there")
    comment: str = Field(default="", description="What the step is for")
    color: Color | None = Field(default=None, description="Marks the step in the query builder")
    group: str | None = Field(default=None, description="Steps in a row with the same group are shown under its name")

    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        """Positional and named arguments of the LazyFrame method."""
        raise NotImplementedError

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        """The next frame. `frames` are the inputs of the transform, by port."""
        values, options = self.arguments()
        return getattr(frame, self.tag())(*values, **options)

    def export(self, context: Context) -> str:
        """The method call as Polars code, without the frame."""
        values, options = self.arguments()
        return f"{self.tag()}({', '.join(filter(None, [*map(repr, values), options_show(options)]))})"

    def ports(self) -> list[str]:
        """The inputs that the op reads besides `data`."""
        return []

    def expressions(self) -> dict[str, str]:
        """Every SQL expression by its place in the op, so that an error is shown on its line."""
        return {}
