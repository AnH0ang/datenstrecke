"""Which columns a model learns from, and how they reach scikit-learn."""

from typing import Literal

import polars as pl

from datenstrecke.engine.errors import DefinitionError, column_missing


def treatment(name: str, dtype: pl.DataType) -> Literal["numeric", "text"]:
    if dtype.is_numeric() or dtype in (pl.Boolean, pl.Null):
        return "numeric"
    if dtype in (pl.String, pl.Categorical, pl.Enum):
        return "text"
    message = f"{name} is {dtype}. Turn it into a number or a category in a query node, or exclude it"
    raise DefinitionError(message, field="features")


def features_choose(schema: pl.Schema, target: str, features: list[str], exclude: list[str]) -> list[str]:
    """The feature columns, checked against the input schema."""
    for place, names in {"target": [target], "features": features, "exclude": exclude}.items():
        for name in names:
            if name not in schema:
                raise DefinitionError(column_missing(name, schema.names()), field=place)
    chosen = features or [name for name in schema.names() if name != target and name not in exclude]
    if target in chosen:
        raise DefinitionError(f"The target {target} cannot be a feature", field="features")
    for name in chosen:
        treatment(name, schema[name])
    return chosen


def matrix(frame: pl.DataFrame, features: list[str]) -> pl.DataFrame:
    """The feature columns in the few types that scikit-learn takes."""
    numeric = [name for name in features if treatment(name, frame.schema[name]) == "numeric"]
    text = [name for name in features if name not in numeric]
    return frame.select(features).with_columns(pl.col(numeric).cast(pl.Float64), pl.col(text).cast(pl.String))
