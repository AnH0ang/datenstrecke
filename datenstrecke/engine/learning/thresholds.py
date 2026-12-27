"""What a classifier with two classes would do at every threshold."""

from typing import Annotated, Any

import polars as pl
from pydantic import Field

from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.learning.answers import Answers

Threshold = Annotated[
    Annotated[float, Field(gt=0, lt=1)] | Annotated[str, Field(pattern=r"^\$\{[^}]+\}$")] | None,
    Field(description="From this probability on, the second of two classes is predicted. A number or ${params.name}"),
]


def threshold_resolve(threshold: float | str | None, context: Context) -> float | None:
    """The threshold as a number. A variable can hold anything, so its value is looked at again."""
    value: Any = context.resolve(threshold)
    if value is not None and (not isinstance(value, int | float) or not 0 < value < 1):
        raise DefinitionError(f"{threshold} is {value}. A threshold is between 0 and 1", field="threshold")
    return value


def thresholds_count(answers: Answers, used: float) -> list[list[float]]:
    """The true positives, false positives, false negatives and true negatives at each threshold.

    From these the Studio computes every metric and every cost while somebody moves the slider.
    """
    if answers.scores is None or not answers.binary:
        return []
    grid = sorted({*(step / 100 for step in range(1, 100)), used})
    rows = pl.DataFrame({"score": answers.scores[:, 1], "positive": answers.positive})
    counted = rows.select(
        pl.struct(
            tp=(pl.col("positive") & (pl.col("score") >= at)).sum(),
            fp=(~pl.col("positive") & (pl.col("score") >= at)).sum(),
            fn=(pl.col("positive") & (pl.col("score") < at)).sum(),
            tn=(~pl.col("positive") & (pl.col("score") < at)).sum(),
        ).alias(str(index))
        for index, at in enumerate(grid)
    )
    return [[at, *counts.values()] for at, counts in zip(grid, counted.row(0), strict=True)]
