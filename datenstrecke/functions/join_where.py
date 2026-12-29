from collections.abc import Iterator, Mapping, Sequence
from typing import Any, Literal

import polars as pl

from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.messages import column_missing
from datenstrecke.functions.pairs import pairs_join


def join_where(
    frame: pl.LazyFrame,
    other: pl.LazyFrame,
    *,
    where: Sequence[Mapping[str, Any]],
    left_on: Sequence[str] = (),
    right_on: Sequence[str] = (),
    how: Literal["inner", "left", "semi", "anti", "anti_other"] = "inner",
    suffix: str = "_right",
) -> pl.LazyFrame:
    """Join rows for which more is true than that their keys are equal.

    A condition compares a `column` here with one or two columns `to` there: `is` says how, and `tolerance` how far
    apart they may be. `anti_other` gives the rows of the other table without a match.
    """
    rows, others = frame.with_row_index("__row"), other.with_row_index("__other")
    here, there = frame.collect_schema(), other.collect_schema()
    left, right = {"__row": pl.col("__row")}, {"__other": pl.col("__other")}
    tests = []
    for index, (key, to) in enumerate(zip(left_on, right_on, strict=True)):
        left[f"__key{index}"], right[f"__to{index}"] = pl.col(key), pl.col(to)
        tests.append(pl.col(f"__key{index}") == pl.col(f"__to{index}"))
    for index, condition in enumerate(where):
        ends = condition["to"] if isinstance(condition["to"], list) else [condition["to"]]
        for name, schema in ((condition["column"], here), *((end, there) for end in ends)):
            if name not in schema:
                raise DefinitionError(column_missing(name, schema))
        left[f"__here{index}"] = pl.col(condition["column"])
        for place, (sign, bound) in enumerate(bounds(condition, there)):
            right[f"__there{index}{place}"] = bound
            tests.append(getattr(pl.col(f"__here{index}"), sign)(pl.col(f"__there{index}{place}")))
    pairs = rows.select(**left).join_where(others.select(**right), *tests).select("__row", "__other")
    match how:
        case "semi" | "anti":
            return rows.join(pairs, on="__row", how=how, maintain_order="left").drop("__row")
        case "anti_other":
            return others.join(pairs, on="__other", how="anti", maintain_order="left").drop("__other")
        case _:
            # As in any other join, the keys are there once.
            return pairs_join(rows, others.drop(right_on), pairs, how, suffix)


SIGNS = {"less": "lt", "at_most": "le", "greater": "gt", "at_least": "ge"}


def bounds(condition: Mapping[str, Any], schema: Mapping[str, pl.DataType]) -> Iterator[tuple[str, pl.Expr]]:
    """What the column here is compared with: each comparison with its other side."""
    kind, to = condition["is"], condition["to"]
    match kind:
        case "between":
            low, high = map(pl.col, to)
        case "within":
            near, tolerance = pl.col(to), condition["tolerance"]
            if isinstance(tolerance, str):
                # A date has no hours that could be added to it.
                time = near.cast(pl.Datetime) if schema.get(to) == pl.Date else near
                low, high = time.dt.offset_by(f"-{tolerance}"), time.dt.offset_by(tolerance)
            else:
                low, high = near - tolerance, near + tolerance
        case _:
            yield SIGNS[kind], pl.col(to)
            return
    yield "ge", low
    yield "le", high
