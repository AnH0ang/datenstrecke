"""What a classifier with two classes would do at every threshold."""

import polars as pl

from datenstrecke.learning.answers import Answers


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
