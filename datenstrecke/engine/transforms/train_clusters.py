import logging
from typing import Annotated, Any, ClassVar, Literal, Self

import polars as pl
from pydantic import Field, PositiveInt, model_validator

from datenstrecke.engine.errors import StepError
from datenstrecke.engine.learning.contest import Trial
from datenstrecke.engine.learning.model import Model
from datenstrecke.engine.learning.recipe import Recipe
from datenstrecke.engine.learning.report import Report
from datenstrecke.engine.learning.unlabeled.clusterers import CLUSTERERS, ClustererName, clusterer_options
from datenstrecke.engine.learning.unlabeled.clustering import clustering_describe
from datenstrecke.engine.learning.unlabeled.fitting import member_build, rows_prepare
from datenstrecke.engine.learning.unlabeled.names import clusters_name
from datenstrecke.engine.learning.unlabeled.silhouettes import rows_some, silhouettes_measure
from datenstrecke.engine.learning.unlabeled.sorting import clusters_sort
from datenstrecke.engine.learning.warnings import Finding
from datenstrecke.engine.transforms.base import Execution, Outcome
from datenstrecke.engine.transforms.base_train_unlabeled import BaseTrainUnlabeled

MOST = 50
"""How many clusters there can be. Nobody looks at more of them."""

type Number = Annotated[int, Field(ge=2, le=MOST)]


class TrainClusters(BaseTrainUnlabeled):
    """Finds groups of similar rows. `predict` then says to which one a row belongs."""

    settled: ClassVar[dict[str, str]] = {
        **BaseTrainUnlabeled.settled,
        **{item.number: "clusters" for item in CLUSTERERS.values()},
        "weight_concentration_prior_type": "algorithm",
    }

    type: Literal["train_clusters"] = "train_clusters"
    algorithm: ClustererName = Field(
        default="kmeans",
        description="How groups are found",
        json_schema_extra=lambda schema: schema.update(options=clusterer_options()),
    )
    clusters: Number | tuple[Number, Number] = Field(
        default=(2, 10),
        description="How many clusters: a number, or the smallest and the largest one to try. The number with the best "
        "silhouette is kept. A Bayesian mixture finds it by itself, up to the largest one",
    )
    names: dict[PositiveInt, Annotated[str, Field(min_length=1)]] = Field(
        default={},
        description="What clusters are called, by their number. The largest one is 1. Others are called Cluster 2",
    )

    @model_validator(mode="after")
    def smallest_first(self) -> Self:
        if isinstance(self.clusters, tuple) and self.clusters[0] >= self.clusters[1]:
            raise ValueError("Give the smallest number of clusters first, and then a larger one")
        return self

    def problems(self) -> list[tuple[str, str]]:
        names = clusters_name(max([MOST, *self.names]), self.names)
        twice = next((name for name in names if names.count(name) > 1), None)
        return [("names", f"Two clusters are called {twice}")] if twice else []

    @property
    def estimator(self) -> str:
        return CLUSTERERS[self.algorithm].estimator

    @property
    def fixed(self) -> dict[str, Any]:
        return CLUSTERERS[self.algorithm].fixed

    @property
    def added(self) -> dict[str, str]:
        graded = CLUSTERERS[self.algorithm].graded
        return {"prediction": "String", **({"probability": "Float64"} if graded else {})}

    def numbers(self, rows: int) -> list[int]:
        """The numbers of clusters to try."""
        low, high = self.clusters if isinstance(self.clusters, tuple) else (self.clusters, self.clusters)
        if rows <= low:
            raise StepError(f"{rows} rows are too few to divide them into {low} clusters")
        found = list(range(low, min(high, rows - 1) + 1))
        return found if CLUSTERERS[self.algorithm].searched else found[-1:]

    def learn(self, execution: Execution, recipe: Recipe, rows: pl.DataFrame) -> Outcome:
        from sklearn.pipeline import make_pipeline

        clusterer, numbers = CLUSTERERS[self.algorithm], self.numbers(rows.height)
        prepare, table = rows_prepare(recipe, rows, scaled=True)
        some, trials, found = rows_some(rows.height, self.seed), [], []
        for number in numbers:
            tried = recipe.tuned({clusterer.number: number})
            estimator = member_build(tried.members[0]).fit(table)
            estimator = clusters_sort(estimator, table, clusterer.least)
            places = estimator.predict(table)
            silhouette = float(silhouettes_measure(table[some], places[some]).mean())
            found.append((silhouette, tried, estimator, places))
            trials.append(Trial(candidate=self.algorithm, params={clusterer.number: number}, value=silhouette))
            logging.getLogger("datenstrecke").info("%s clusters: silhouette %.4g", places.max() + 1, silhouette)
        # The first of several equal ones has the fewest clusters.
        silhouette, recipe, estimator, places = max(found, key=lambda item: item[0])
        count = int(places.max()) + 1
        if count == 1:
            raise StepError("The rows are one single group, so there are no clusters. Other features may divide them")
        model = Model(
            estimator=make_pipeline(prepare, estimator),
            features=recipe.features,
            metrics={"silhouette": silhouette, "clusters": count},
            params=recipe.params,
            schema={name: str(rows.schema[name]) for name in recipe.features},
            recipe=recipe,
            names=clusters_name(count, self.names),
        )
        report = Report(
            metric="silhouette",
            trials=trials if len(trials) > 1 else [],
            clusters=clustering_describe(model, rows, table, places, self.seed),
        )
        if spare := [name for number, name in self.names.items() if number > count]:
            message = f"There are only {count} clusters, so none is called {', '.join(spare)}. Look at the names again"
            report.warnings.append(Finding(code="names", message=message))
        return self.outcome(execution, model, rows, report)
