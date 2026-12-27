from typing import Any, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.errors import DefinitionError, suggest
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.learning.estimators import Task, estimator_build, estimator_class, task_of
from datenstrecke.engine.learning.features import features_lost
from datenstrecke.engine.learning.fitting import model_fit
from datenstrecke.engine.learning.model import Model
from datenstrecke.engine.transforms.base_train import BaseTrain


class Train(BaseTrain):
    """Fits an estimator by its import path, and prepares each column for it."""

    type: Literal["train"] = "train"
    estimator: str = Field(description="Import path of a scikit-learn compatible class")

    def learns(self) -> Task:
        return task_of(estimator_class(self.estimator)())

    def settings_check(self, context: Context, label: pl.DataType) -> None:
        estimator = estimator_class(self.estimator)()
        # LightGBM and XGBoost take more parameters than they list.
        known = estimator.get_params() if not self.estimator.startswith(("lightgbm.", "xgboost.")) else self.params
        for name in self.params:
            if name not in known:
                message = f"{type(estimator).__name__} has no parameter {name}{suggest(name, known)}"
                raise DefinitionError(message, field=f"params.{name}")

    def fit(self, rows: pl.DataFrame, features: list[str], params: dict[str, Any], context: Context) -> Model:
        return model_fit(estimator_build(self.estimator, params, self.seed), rows, self.target, features, params)

    def unused(self, rows: pl.DataFrame, features: list[str]) -> list[str]:
        return features_lost(rows, features)
