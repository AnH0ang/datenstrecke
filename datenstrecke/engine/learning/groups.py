"""The metrics of a model for each value of a column."""

import warnings

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.learning.answers import Answers
from datenstrecke.engine.learning.metrics import metrics_measure
from datenstrecke.engine.learning.numbers import rounded, shown

MOST = 20
"""How many groups of a column are told apart. The smaller ones are counted together."""
EMPTY, OTHERS = "(empty)", "(others)"


class Group(BaseModel):
    value: str
    rows: int
    metrics: dict[str, float]


class Grouping(BaseModel):
    column: str
    groups: list[Group]


def groups_name(column: pl.Series) -> pl.Series:
    """The group of every row. Numbers with many values are cut into quarters."""
    if column.dtype.is_numeric() and column.n_unique() > MOST // 2:
        breaks = sorted({value for part in (0.25, 0.5, 0.75) if (value := column.quantile(part)) is not None})
        named, last = pl.when(pl.col(column.name).is_null()).then(pl.lit(EMPTY)), ""
        for at in breaks:
            label = f"{last} to {shown(at)}" if last else f"up to {shown(at)}"
            named, last = named.when(pl.col(column.name) <= at).then(pl.lit(label)), shown(at)
        return column.to_frame().select(named.otherwise(pl.lit(f"over {last}")).alias(column.name)).to_series()
    named = column.cast(pl.String).fill_null(EMPTY)
    largest = named.value_counts(sort=True)[named.name].head(MOST)
    return named if named.n_unique() <= MOST else named.set(~named.is_in(largest.implode()), OTHERS)


def groups_count(column: pl.Series, named: pl.Series) -> list[tuple[str, int]]:
    """Every group with its rows: numbers in their order, and texts with the largest group first."""
    rows = pl.DataFrame({"value": column, "group": named}).group_by("group").agg(pl.len(), pl.col("value").min())
    numeric = column.dtype.is_numeric()
    ordered = rows.sort("value" if numeric else "len", "group", descending=[not numeric, False], nulls_last=True)
    return list(ordered.select("group", "len").iter_rows())


def groups_measure(answers: Answers, frame: pl.DataFrame, columns: list[str]) -> list[Grouping]:
    found = []
    for name in columns:
        named = groups_name(frame[name])
        groups = []
        for value, rows in groups_count(frame[name], named):
            with warnings.catch_warnings():
                # A small group often lacks a class, and scikit-learn would say so for each of them.
                warnings.simplefilter("ignore")
                measured = metrics_measure(answers.part(named == value))
            groups.append(Group(value=value, rows=rows, metrics={key: rounded(item) for key, item in measured.items()}))
        found.append(Grouping(column=name, groups=groups))
    return found
