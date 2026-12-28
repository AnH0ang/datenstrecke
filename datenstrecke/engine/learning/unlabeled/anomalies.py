from typing import Any

from pydantic import BaseModel

from datenstrecke.engine.learning.numbers import rounded

BINS = 40


class Anomalies(BaseModel):
    """How strange the rows are that a version learned from. The rows themselves are not recorded."""

    rows: int
    """How many are marked."""
    limit: float
    """Rows with a higher score are marked."""
    edges: list[float]
    counts: list[int]
    """How many rows have a score between two edges."""


def anomalies_describe(scores: Any, limit: float) -> Anomalies:
    import numpy as np

    counts, edges = np.histogram(scores, BINS)
    return Anomalies(
        rows=int((scores > limit).sum()),
        limit=rounded(limit),
        edges=[rounded(edge) for edge in edges],
        counts=counts.tolist(),
    )
