from typing import Any


def clusters_sort(estimator: Any, table: Any, least: float = 0) -> Any:
    """Puts the largest cluster first. One without more than this share of the rows is left out."""
    import numpy as np

    names = ["cluster_centers_", "weights_", "means_", "weight_concentration_", "mean_precision_"]
    if getattr(estimator, "covariance_type", None) != "tied":
        names += ["covariances_", "precisions_", "precisions_cholesky_", "degrees_of_freedom_"]
    # The rows of a cluster that is left out go to others, which can change their order.
    for fewest in (least * len(table), 0):
        counts = np.bincount(estimator.predict(table))
        order = np.argsort(-counts, kind="stable")
        order = order[counts[order] > fewest]
        for name in names:
            if hasattr(estimator, name):
                setattr(estimator, name, getattr(estimator, name)[order])
    if hasattr(estimator, "labels_"):
        estimator.labels_ = estimator.predict(table)
    number = "n_clusters" if hasattr(estimator, "n_clusters") else "n_components"
    return estimator.set_params(**{number: len(order)})
