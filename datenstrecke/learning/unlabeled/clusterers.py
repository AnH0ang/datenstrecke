"""The algorithms that a `train_clusters` transform offers, as data. The Studio reads them from the JSON Schema."""

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

type ClustererName = Literal["kmeans", "gaussian_mixture", "bayesian_mixture"]


@dataclass(frozen=True)
class Clusterer:
    label: str
    hint: str
    estimator: str
    """The import path of its class."""
    number: str
    """Its argument for the number of clusters."""
    searched: bool = True
    """Whether several numbers are tried. If not, it finds the number by itself, up to the largest one."""
    least: float = 0
    """A cluster with a smaller share of the rows is left out. Whoever asks for a number gets that many."""
    graded: bool = True
    """Whether it says how sure it is of a cluster."""
    fixed: dict[str, Any] = field(default_factory=dict)
    """Arguments that are better than the usual ones."""
    params: tuple[str, ...] = ()
    """The arguments that are worth a change."""


CLUSTERERS: dict[ClustererName, Clusterer] = {
    "kmeans": Clusterer(
        "K-means",
        "Round groups, each around its middle. Fast, and a good start",
        "sklearn.cluster.KMeans",
        "n_clusters",
        graded=False,
        fixed={"n_init": 10},
        params=("n_init", "max_iter", "tol"),
    ),
    "gaussian_mixture": Clusterer(
        "Gaussian mixture",
        "Groups of any size and stretch, and how sure it is of each row",
        "sklearn.mixture.GaussianMixture",
        "n_components",
        fixed={"n_init": 3, "max_iter": 500},
        params=("covariance_type", "reg_covar", "n_init", "max_iter"),
    ),
    "bayesian_mixture": Clusterer(
        "Bayesian mixture",
        "A Gaussian mixture that finds the number of groups by itself",
        "sklearn.mixture.BayesianGaussianMixture",
        "n_components",
        searched=False,
        least=0.01,
        fixed={"weight_concentration_prior_type": "dirichlet_distribution", "max_iter": 500},
        params=("covariance_type", "weight_concentration_prior", "reg_covar", "n_init", "max_iter"),
    ),
}


def clusterer_options() -> list[Any]:
    """What the form offers."""
    return [{"value": name, **asdict(item)} for name, item in CLUSTERERS.items()]
