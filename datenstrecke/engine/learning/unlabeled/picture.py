from typing import Any

from pydantic import BaseModel

from datenstrecke.engine.learning.numbers import rounded

POINTS = 1_000


class Picture(BaseModel):
    """Rows on a flat map on which similar ones are close to each other: the first two principal components."""

    points: list[tuple[float, float, int]]
    """Two places and the number of the cluster, from 0 on."""
    kept: float
    """Which share of the differences between the rows the map shows."""


def picture_draw(table: Any, places: Any) -> Picture:
    import numpy as np
    from sklearn.decomposition import PCA

    wide = min(2, *table.shape)
    components = PCA(wide, random_state=0).fit(table)
    flat = np.pad(components.transform(table[:POINTS]), ((0, 0), (0, 2 - wide)))
    # Rows that are all the same have no differences to show.
    kept = float(np.nan_to_num(components.explained_variance_ratio_).sum())
    points = [(rounded(x), rounded(y), int(place)) for (x, y), place in zip(flat, places, strict=False)]
    return Picture(points=points, kept=rounded(kept))
