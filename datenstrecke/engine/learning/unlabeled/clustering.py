"""What a version of a clustering records about its clusters."""

from typing import Any

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.learning.model import Model
from datenstrecke.engine.learning.numbers import rounded
from datenstrecke.engine.learning.unlabeled.picture import Picture, picture_draw
from datenstrecke.engine.learning.unlabeled.silhouettes import rows_some, silhouettes_measure
from datenstrecke.engine.learning.unlabeled.traits import Trait, traits_find

STEPS = 40
"""How many silhouettes of a cluster are drawn."""


class Cluster(BaseModel):
    name: str
    rows: int
    silhouette: float
    """The average over its rows."""
    silhouettes: list[float]
    """Of some rows, the best first."""


class Clustering(BaseModel):
    clusters: list[Cluster]
    """The largest first."""
    traits: list[Trait]
    """The ones in which the clusters differ the most come first."""
    picture: Picture


def clustering_describe(model: Model, rows: pl.DataFrame, table: Any, places: Any, seed: int) -> Clustering:
    """`table` are the rows as the estimator sees them, and `places` the number of the cluster of each, from 0 on."""
    import numpy as np

    some = rows_some(len(table), seed)
    measured, own = silhouettes_measure(table[some], places[some]), places[some]
    clusters = []
    for place, name in enumerate(model.classes):
        found = -np.sort(-measured[own == place])
        steps = np.linspace(0, len(found) - 1, min(len(found), STEPS)).round().astype(int)
        clusters.append(
            Cluster(
                name=name,
                rows=int((places == place).sum()),
                silhouette=rounded(found.mean()) if len(found) else 0,
                silhouettes=[rounded(value) for value in found[steps]],
            )
        )
    traits = traits_find(rows, model.columns(rows.schema), places)
    return Clustering(clusters=clusters, traits=traits, picture=picture_draw(table[some], own))
