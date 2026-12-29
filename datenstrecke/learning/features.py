"""Which columns a model learns from, and which of them it learns nothing from."""

import polars as pl

from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.messages import column_missing
from datenstrecke.learning.columns import Column, kind_of

RARE = 0.01
"""A category in fewer than this share of the rows gets no column of its own."""


def features_choose(schema: pl.Schema, target: str | None, features: list[str], exclude: list[str]) -> list[str]:
    """The feature columns, checked against the input schema. The target is None for a model that learns without one."""
    for place, names in {
        "target": [] if target is None else [target],
        "features": features,
        "exclude": exclude,
    }.items():
        for name in names:
            if name not in schema:
                raise DefinitionError(column_missing(name, schema.names()), field=place)
    chosen = features or [name for name in schema.names() if name != target and name not in exclude]
    if target in chosen:
        raise DefinitionError(f"The target {target} cannot be a feature", field="features")
    for name in chosen:
        kind_of(name, schema[name], {})
    return chosen


def features_lost(rows: pl.DataFrame, columns: list[Column]) -> list[str]:
    """The categories without a single frequent value. Their one-hot encoding is the same for every row."""
    encoded = [
        column.name for column in columns if column.kind == "category" and column.way.encode in (None, "one_hot")
    ]
    counts = {name: rows[name].drop_nulls().value_counts()["count"] for name in encoded}
    # That a value is missing can be frequent, and says nothing of the texts.
    return [name for name, found in counts.items() if len(found) and not (found >= RARE * rows.height).any()]
