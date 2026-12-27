"""Where a model is wrong: a small tree that tells its good predictions from its bad ones."""

import polars as pl

from datenstrecke.engine.learning.fitting import model_fit
from datenstrecke.engine.learning.inputs import sample_take
from datenstrecke.engine.learning.judged import Judged
from datenstrecke.engine.learning.model import Model
from datenstrecke.engine.learning.trees import Tree, tree_read

WRONG = "__wrong"
MOST = 50_000
"""More rows make the tree slower and not better, because it has eight leaves at most."""


def mistakes_find(model: Model, judged: Judged, frame: pl.DataFrame) -> Tree | None:
    """Segments of the rows with the share of wrong predictions, or for a regression with the average error."""
    from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor

    marked = sample_take(frame.with_columns(pl.Series(WRONG, judged.wrong)), MOST)
    if marked[WRONG].n_unique() < 2:
        return None
    kind = DecisionTreeRegressor if judged.task == "regression" else DecisionTreeClassifier
    # A segment of a few rows would only repeat the chance.
    estimator = kind(max_depth=3, min_samples_leaf=max(marked.height // 50, 10), random_state=0)
    return tree_read(model_fit(estimator, marked, WRONG, model.features, {}))
