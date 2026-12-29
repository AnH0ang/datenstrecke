from typing import Any

SOME = 5_000
"""How many rows are measured. Each of them is compared with all others."""


def rows_some(rows: int, seed: int) -> Any:
    """The places of some rows, in a random order."""
    import numpy as np

    return np.random.default_rng(seed).permutation(rows)[:SOME]


def silhouettes_measure(table: Any, labels: Any) -> Any:
    """How much closer each row is to its own cluster than to the next one.

    1 is inside its own, 0 is between two, and less than 0 is closer to the other one.
    """
    import numpy as np
    from sklearn.metrics import silhouette_samples

    # Among a few rows, the smaller clusters can be missing. One cluster alone is not apart from anything.
    if len(np.unique(labels)) not in range(2, len(labels)):
        return np.zeros(len(labels))
    return silhouette_samples(table, labels)
