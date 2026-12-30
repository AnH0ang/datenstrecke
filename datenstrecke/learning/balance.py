"""More attention for rare classes."""

from typing import Any, Literal

type Balance = Literal["weights", "oversample", "smote"]


def oversample(table: Any, labels: Any, weights: Any | None, *, smote: bool, seed: int) -> tuple[Any, Any, Any | None]:
    """As many rows of every class as of the most frequent one.

    Rows of rare classes are repeated. With SMOTE, each repeated row moves some way towards a similar one of its class.
    """
    import numpy as np
    from sklearn.neighbors import NearestNeighbors

    random = np.random.default_rng(seed)
    classes, counts = np.unique(labels, return_counts=True)
    tables, places = [table], [np.arange(len(labels))]
    for label, count in zip(classes, counts, strict=True):
        members, missing = np.flatnonzero(labels == label), counts.max() - count
        if not missing:
            continue
        place = random.choice(members, missing)
        made = table[place]
        if smote and count > 1:
            similar = NearestNeighbors(n_neighbors=min(count, 6)).fit(table[members])
            near = np.asarray(similar.kneighbors(made, return_distance=False))[:, 1:]
            other = near[np.arange(missing), random.integers(near.shape[1], size=missing)]
            made = made + random.random((missing, 1)) * (table[members[other]] - made)
        tables.append(made)
        places.append(place)
    chosen = np.concatenate(places)
    return np.vstack(tables), labels[chosen], None if weights is None else weights[chosen]
