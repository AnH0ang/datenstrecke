"""The ops of a query transform. An op is one class, and its single field is its key in YAML."""

import re
from abc import ABC
from typing import Annotated, Any, ClassVar, Literal

import polars as pl
from pydantic import Field, NonNegativeInt, field_validator, model_validator

from datenstrecke.engine.dtypes import TypeName, type_parse
from datenstrecke.engine.expressions import Context, Frames
from datenstrecke.engine.family import Keyed, Strict

Columns = Annotated[list[str], Field(min_length=1)]


def options_show(options: dict[str, Any]) -> str:
    return ", ".join(f"{name}={value!r}" for name, value in options.items())


class Op(Keyed, ABC):
    """One step of a query.

    Most ops are one call of the LazyFrame method that has their name. They only say with which arguments.
    Any other op says itself how it is applied and how it reads as code.
    """

    registry: ClassVar[dict[str, Any]] = {}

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


# ------------------------------------------------------------------ columns


class Select(Op):
    select: Columns = Field(description="Columns to keep, in order")

    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        return [self.select], {}


class Drop(Op):
    drop: Columns = Field(description="Columns to remove")

    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        return [self.drop], {}


class Rename(Op):
    rename: Annotated[dict[str, str], Field(min_length=1, description="Old name to new name")]

    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        return [self.rename], {}


class Cast(Op):
    cast: Annotated[dict[str, TypeName], Field(min_length=1, description="Column to Polars type")]

    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        return [{column: type_parse(name) for column, name in self.cast.items()}], {}

    def export(self, context: Context) -> str:
        return "cast({" + ", ".join(f"{column!r}: pl.{name}" for column, name in self.cast.items()) + "})"


class WithColumns(Op):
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


def expressions_show(expressions: dict[str, str], context: Context) -> str:
    lines = [f"        pl.sql_expr({context.render(sql)!r}).alias({name!r}),\n" for name, sql in expressions.items()]
    return f"\n{''.join(lines)}    "


# ------------------------------------------------------------------ rows


class Filter(Op):
    filter: str = Field(description="Keeps the rows for which this is true")

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        return frame.sql(f"SELECT * FROM self WHERE {context.render(self.filter)}")

    def export(self, context: Context) -> str:
        return f"filter(pl.sql_expr({context.render(self.filter)!r}))"


class Sort(Op):
    sort: Columns = Field(description="Terms such as `spend DESC NULLS LAST`")

    @field_validator("sort", mode="before")
    @classmethod
    def one_term(cls, value: Any) -> Any:
        return [value] if isinstance(value, str) else value

    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        pattern = r'\s*"?(.+?)"?(?:\s+(ASC|DESC))?(?:\s+NULLS\s+(FIRST|LAST))?\s*'
        terms = [re.findall(f"^{pattern}$", term, re.IGNORECASE)[0] for term in self.sort]
        return [[column for column, _, _ in terms]], {
            "descending": [order.upper() == "DESC" for _, order, _ in terms],
            "nulls_last": [nulls.upper() == "LAST" for _, _, nulls in terms],
            "maintain_order": True,
        }


class Limit(Op):
    limit: NonNegativeInt = Field(description="Number of rows to keep from the top")

    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        return [self.limit], {}


class UniqueBy(Strict):
    by: list[str] = Field(default=[], description="Key columns. Empty means all columns")
    keep: Literal["first", "last", "any", "none"] = "first"


class Unique(Op):
    unique: UniqueBy = Field(description="Keeps one row per key")

    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        return [self.unique.by or None], {"keep": self.unique.keep, "maintain_order": True}


class DropNulls(Op):
    drop_nulls: list[str] = Field(description="Columns to test. Empty means all columns")

    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        return [self.drop_nulls or None], {}


class Fill(Strict):
    columns: Columns
    value: bool | int | float | str | None = None
    strategy: Literal["forward", "backward", "min", "max", "mean", "zero", "one"] | None = None

    @model_validator(mode="after")
    def one_source(self) -> "Fill":
        if (self.value is None) == (self.strategy is None):
            raise ValueError("Give either value or strategy")
        return self


class FillNull(Op):
    fill_null: Fill = Field(description="Replaces nulls by a value or a strategy")

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        fill = self.fill_null
        return frame.with_columns(pl.col(fill.columns).fill_null(value=fill.value, strategy=fill.strategy))

    def export(self, context: Context) -> str:
        fill = self.fill_null
        source = f"strategy={fill.strategy!r}" if fill.strategy else repr(fill.value)
        return f"with_columns(pl.col({fill.columns!r}).fill_null({source}))"


# ------------------------------------------------------------------ shape


class Grouping(Strict):
    by: list[str] = Field(description="Columns that form a group")
    agg: Annotated[dict[str, str], Field(min_length=1, description="Name to aggregate expression")]


class GroupBy(Op):
    group_by: Grouping = Field(description="One row per group")

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        keys = [f'"{column}"' for column in self.group_by.by]
        aggregates = [f'{context.render(sql)} AS "{name}"' for name, sql in self.group_by.agg.items()]
        grouped = f" GROUP BY {', '.join(keys)}" if keys else ""
        return frame.sql(f"SELECT {', '.join(keys + aggregates)} FROM self{grouped}")

    def export(self, context: Context) -> str:
        return f"group_by({self.group_by.by!r}).agg({expressions_show(self.group_by.agg, context)})"

    def expressions(self) -> dict[str, str]:
        return {f"agg.{name}": sql for name, sql in self.group_by.agg.items()}


class Pivoting(Strict):
    on: str = Field(description="The column whose values become columns")
    on_columns: Annotated[list[str | int | bool], Field(min_length=1, description="The values to turn into columns")]
    index: Columns
    values: str
    aggregate: Literal["first", "last", "min", "max", "sum", "mean", "median", "len"] = "first"


class Pivot(Op):
    pivot: Pivoting = Field(description="Turns the values of a column into columns")

    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        pivot = self.pivot
        return [pivot.on], {
            "on_columns": pivot.on_columns,
            "index": pivot.index,
            "values": pivot.values,
            "aggregate_function": pivot.aggregate,
            "maintain_order": True,
        }


class Unpivoting(Strict):
    on: Columns = Field(description="Columns that become rows")
    index: list[str] = []
    variable_name: str = "variable"
    value_name: str = "value"


class Unpivot(Op):
    unpivot: Unpivoting = Field(description="Turns columns into rows")

    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        return [], self.unpivot.model_dump()


class Explode(Op):
    explode: Columns = Field(description="List columns to turn into rows")

    def arguments(self) -> tuple[list[Any], dict[str, Any]]:
        return [self.explode], {}


# ------------------------------------------------------------------ other inputs


class JoinWith(Strict):
    with_: str = Field(alias="with", description="The input to join, by its port")
    on: list[str] = Field(default=[], description="Key columns with the same name on both sides")
    left_on: list[str] = []
    right_on: list[str] = []
    how: Literal["inner", "left", "right", "full", "semi", "anti", "cross"] = "inner"
    suffix: str = "_right"


class Join(Op):
    join: JoinWith = Field(description="Adds the columns of another input")

    def ports(self) -> list[str]:
        return [self.join.with_]

    def options(self) -> dict[str, Any]:
        join = self.join
        options: dict[str, Any] = {"how": join.how, "suffix": join.suffix, "maintain_order": "left"}
        if join.how == "cross":
            return options
        if not join.on:
            return {"left_on": join.left_on, "right_on": join.right_on, **options}
        return {"on": join.on, **options, **({"coalesce": True} if join.how == "full" else {})}

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        return frame.join(frames[self.join.with_], **self.options())

    def export(self, context: Context) -> str:
        return f"join({self.join.with_}, {options_show(self.options())})"


class AsofWith(Strict):
    with_: str = Field(alias="with", description="The input to join, by its port")
    on: str = Field(description="The time or number column to match on")
    by: list[str] = []
    strategy: Literal["backward", "forward", "nearest"] = "backward"
    tolerance: str | int | float | None = None


class JoinAsof(Op):
    join_asof: AsofWith = Field(description="Joins the nearest earlier or later row")

    def ports(self) -> list[str]:
        return [self.join_asof.with_]

    def options(self) -> dict[str, Any]:
        join = self.join_asof
        return {"on": join.on, "by": join.by or None, "strategy": join.strategy, "tolerance": join.tolerance}

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        on = self.join_asof.on
        return frame.sort(on).join_asof(frames[self.join_asof.with_].sort(on), **self.options())

    def export(self, context: Context) -> str:
        on = self.join_asof.on
        return f"sort({on!r}).join_asof({self.join_asof.with_}.sort({on!r}), {options_show(self.options())})"


class ConcatWith(Strict):
    with_: Columns = Field(alias="with", description="The inputs to append, by their ports")
    how: Literal["vertical", "vertical_relaxed", "diagonal", "diagonal_relaxed"] = "vertical"


class Concat(Op):
    concat: ConcatWith = Field(description="Appends the rows of other inputs")

    def ports(self) -> list[str]:
        return self.concat.with_

    def apply(self, frame: pl.LazyFrame, frames: Frames, context: Context) -> pl.LazyFrame:
        return pl.concat([frame, *(frames[port] for port in self.concat.with_)], how=self.concat.how)

    def export(self, context: Context) -> str:
        return f"pipe(lambda lf: pl.concat([lf, {', '.join(self.concat.with_)}], how={self.concat.how!r}))"
