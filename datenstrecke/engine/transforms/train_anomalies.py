from typing import Annotated, Any, ClassVar, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.learning.model import Model
from datenstrecke.engine.learning.recipe import Recipe
from datenstrecke.engine.learning.report import Report
from datenstrecke.engine.learning.unlabeled.anomalies import anomalies_describe
from datenstrecke.engine.learning.unlabeled.fitting import member_build, rows_prepare
from datenstrecke.engine.transforms.base import Execution, Outcome
from datenstrecke.engine.transforms.base_train_unlabeled import BaseTrainUnlabeled


class TrainAnomalies(BaseTrainUnlabeled):
    """Learns what is usual. `predict` then gives each row a score, and marks the ones that are unlike the others."""

    settled: ClassVar[dict[str, str]] = {**BaseTrainUnlabeled.settled, "contamination": "share"}

    type: Literal["train_anomalies"] = "train_anomalies"
    share: Annotated[float, Field(gt=0, le=0.5)] = Field(
        default=0.01, description="Which share of the rows is expected to be unusual. So many of them are marked"
    )
    params: dict[str, Any] = Field(
        default={},
        description="Arguments for the isolation forest",
        json_schema_extra={"options": ["n_estimators", "max_samples", "max_features", "bootstrap"]},
    )

    @property
    def estimator(self) -> str:
        return "sklearn.ensemble.IsolationForest"

    @property
    def added(self) -> dict[str, str]:
        return {"prediction": "Boolean", "score": "Float64"}

    def learn(self, execution: Execution, recipe: Recipe, rows: pl.DataFrame) -> Outcome:
        from sklearn.pipeline import make_pipeline

        recipe = recipe.tuned({"contamination": self.share})
        prepare, table = rows_prepare(recipe, rows, scaled=False)
        model = Model(
            estimator=make_pipeline(prepare, member_build(recipe.members[0]).fit(table)),
            features=recipe.features,
            params=recipe.params,
            schema={name: str(rows.schema[name]) for name in recipe.features},
            recipe=recipe,
        )
        found = anomalies_describe(model.outputs(rows)[:, 0], model.limit)
        model.metrics = {"anomalies": found.rows, "share": found.rows / rows.height}
        return self.outcome(execution, model, rows, Report(metric="anomalies", anomalies=found))
