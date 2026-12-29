from typing import Literal

import polars as pl

from datenstrecke.core.exceptions import DefinitionError


def compare_rows(frame: pl.LazyFrame, other: pl.LazyFrame, keep: Literal["both", "only_here"] = "both") -> pl.LazyFrame:
    """Keep the rows that another table has as well, or the ones that it lacks. Whole rows are compared."""
    here, there = frame.collect_schema(), other.collect_schema()
    apart = [
        f"{name} is {here[name]} here and {there[name]} there"
        if name in here and name in there
        else f"{name} is only {'here' if name in here else 'there'}"
        for name in dict.fromkeys([*here, *there])
        if here.get(name) != there.get(name)
    ]
    if apart:
        raise DefinitionError(f"Both tables need the same columns: {', '.join(apart)}")
    how = "semi" if keep == "both" else "anti"
    return frame.join(other, on=here.names(), how=how, nulls_equal=True, maintain_order="left")
