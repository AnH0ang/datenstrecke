"""Fits an estimator on a Polars frame."""

from typing import Any

import polars as pl

from datenstrecke.engine.learning.features import RARE, matrix, treatment
from datenstrecke.engine.learning.model import Model


def model_fit(estimator: Any, frame: pl.DataFrame, target: str, features: list[str], params: dict[str, Any]) -> Model:
    """A copy of the estimator, fitted together with the preparation that each column type needs."""
    from sklearn.base import clone
    from sklearn.compose import ColumnTransformer
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import OneHotEncoder

    numeric = [name for name in features if treatment(name, frame.schema[name]) == "numeric"]
    text = [name for name in features if name not in numeric]
    encoder = OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=RARE, sparse_output=False)
    prepare = ColumnTransformer(
        [("numeric", SimpleImputer(strategy="median", keep_empty_features=True), numeric), ("text", encoder, text)],
        verbose_feature_names_out=False,
    )
    fitted = make_pipeline(prepare, clone(estimator)).fit(matrix(frame, features), frame.get_column(target).to_numpy())
    schema = {name: str(frame.schema[name]) for name in features}
    return Model(estimator=fitted, features=features, target=target, params=params, schema=schema)
