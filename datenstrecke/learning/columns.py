"""What a transform can say about a feature column, and what is usual for its type."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Annotated, Literal, Self

import polars as pl
from pydantic import Field, model_validator

from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.family import BaseSpec, unset
from datenstrecke.core.messages import column_missing

type Kind = Literal["number", "category", "text", "date"]
type DatePart = Literal[
    "year", "quarter", "month", "week", "day", "day_of_year", "weekday", "weekend", "hour", "minute"
]
type Cycle = Literal["quarter", "month", "week", "day", "day_of_year", "weekday", "hour", "minute"]

CLOCK = {"hour", "minute"}
"""The parts that a date without a time of day does not have."""
SETTINGS: dict[Kind, list[str]] = {
    "number": ["missing", "fill", "flag", "scale"],
    "category": ["missing", "fill", "encode", "scale"],
    "text": ["words"],
    "date": ["missing", "flag", "parts", "cycles", "scale"],
}
"""What can be said about a column of each kind."""
FILLINGS: dict[Kind, list[str]] = {
    "number": ["median", "mean", "most_frequent", "constant"],
    "category": ["most_frequent", "constant"],
    "date": ["median", "mean", "most_frequent"],
}
NUMBERED = ("ordinal", "frequency", "target")
"""The encodings that make one number of a category. The others leave nothing to scale."""


def kinds_of(dtype: pl.DataType) -> list[Kind]:
    """How a column can be read, the usual way first. Empty for a type that no model learns from."""
    if dtype.is_numeric() or dtype in (pl.Boolean, pl.Null):
        return ["number", "category"]
    if dtype in (pl.String, pl.Categorical, pl.Enum):
        return ["category", "text"]
    return ["date"] if dtype in (pl.Date, pl.Datetime) else []


class Preparation(BaseSpec):
    """How one feature column becomes numbers. What is left out stays as it is usual for the column."""

    kind: Kind | None = Field(
        default=None,
        exclude_if=unset,
        description="What the values are. Empty follows the type of the column: a string is a category",
    )
    missing: Literal["median", "mean", "most_frequent", "constant"] | None = Field(
        default=None,
        exclude_if=unset,
        description="What a missing value becomes. Empty is the median, and for a category a value of its own",
    )
    fill: float | str | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="What a missing value becomes with `missing: constant`",
    )
    flag: bool = Field(
        default=False,
        exclude_if=lambda on: not on,
        description="Adds a column that says whether the value was missing",
    )
    encode: Literal["one_hot", "ordinal", "frequency", "target", "native"] | None = Field(
        default=None,
        exclude_if=unset,
        description="How a category becomes a number. Empty is one column per frequent value (one_hot)",
    )
    scale: Literal["standard", "min_max", "robust", "none"] | None = Field(
        default=None,
        exclude_if=unset,
        description="Brings numbers to the same size. Empty is standard for the algorithms that need it",
    )
    parts: list[DatePart] = Field(
        default=[], exclude_if=unset, description="What of a date becomes a number. Weekdays count from Monday, 1"
    )
    cycles: list[Cycle] = Field(
        default=[],
        exclude_if=unset,
        description="Parts of a date as sine and cosine, so that December is next to January",
    )
    words: Annotated[int, Field(ge=1, le=1000)] | None = Field(
        default=None, exclude_if=unset, description="How many words of a text get a column. Empty is 100"
    )

    @model_validator(mode="after")
    def one_filling(self) -> Self:
        if (self.missing == "constant") != (self.fill is not None):
            raise ValueError("`missing: constant` and `fill` need each other")
        return self

    def check(self, name: str, dtype: pl.DataType) -> None:
        """Raise an error when a column of this type cannot be prepared like that."""

        def refuse(place: str, message: str) -> None:
            raise DefinitionError(message, field=f"prepare.{name}.{place}")

        kinds = kinds_of(dtype)
        kind = self.kind or kinds[0]
        if kind not in kinds:
            refuse("kind", f"{name} is {dtype}, which can only be read as {' or '.join(kinds)}")
        for place in self.model_dump(exclude={"kind"}):
            if place not in SETTINGS[kind]:
                refuse(place, f"{name} is read as {kind}, which has no `{place}` but {', '.join(SETTINGS[kind])}")
        if self.missing and self.missing not in FILLINGS[kind]:
            refuse("missing", f"{name} is read as {kind}. Fill it with {', '.join(FILLINGS[kind])}")
        if kinds[0] == "number" and isinstance(self.fill, str):
            refuse("fill", f"{name} holds numbers, and {self.fill} is none")
        if kind == "category" and self.scale and self.encode not in NUMBERED:
            refuse("scale", f"Only the encodings {', '.join(NUMBERED)} make numbers of {name} that can be scaled")
        if dtype == pl.Date and CLOCK & {*self.parts, *self.cycles}:
            refuse("parts", f"{name} has no time of day")


USUAL = Preparation()


@dataclass(frozen=True)
class Column:
    """A feature with everything that is known about how it is prepared."""

    name: str
    kind: Kind
    numeric: bool = False
    """Whether it holds numbers, which can stand for categories as well."""
    clock: bool = False
    """Whether a date has a time of day."""
    way: Preparation = USUAL

    @property
    def fill(self) -> float | str | None:
        """What a missing value becomes, in the type that `matrix` gives the column."""
        fill = self.way.fill
        return fill if fill is None or self.numeric else str(fill).removesuffix(".0")


def kind_of(name: str, dtype: pl.DataType, prepare: Mapping[str, Preparation]) -> Kind:
    kinds = kinds_of(dtype)
    if not kinds:
        message = f"{name} is {dtype}. Turn it into a number or a category in a query node, or exclude it"
        raise DefinitionError(message, field="features")
    return prepare.get(name, USUAL).kind or kinds[0]


def preparations_check(prepare: Mapping[str, Preparation], schema: pl.Schema, features: list[str]) -> None:
    """Raise an error when a column cannot be prepared as somebody wrote it down."""
    for name, way in prepare.items():
        if name not in schema:
            raise DefinitionError(column_missing(name, schema.names()), field=f"prepare.{name}")
        if name not in features:
            raise DefinitionError(f"{name} is no feature of the model", field=f"prepare.{name}")
        way.check(name, schema[name])


def columns_of(
    names: Iterable[str], types: Mapping[str, pl.DataType], prepare: Mapping[str, Preparation]
) -> list[Column]:
    return [
        Column(
            name=name,
            kind=kind_of(name, types[name], prepare),
            numeric=kinds_of(types[name])[0] == "number",
            clock=types[name] == pl.Datetime,
            way=prepare.get(name, USUAL),
        )
        for name in names
    ]


def matrix(frame: pl.DataFrame, features: list[str]) -> pl.DataFrame:
    """The feature columns in the few types that a preparation takes."""
    found = []
    for name in features:
        column, dtype = pl.col(name), frame.schema[name]
        if dtype.is_temporal():
            # The time that people read counts, wherever they are.
            zoned = isinstance(dtype, pl.Datetime) and dtype.time_zone
            column = (column.dt.replace_time_zone(None) if zoned else column).cast(pl.Datetime("us"))
        else:
            number = dtype.is_numeric() or dtype in (pl.Boolean, pl.Null)
            column = column.cast(pl.Float64 if number else pl.String)
        found.append(column)
    return frame.select(found)
