"""Where a model is wrong: a small tree that tells its good predictions from its bad ones."""

import polars as pl

from datenstrecke.engine.learning.algorithms import Task
from datenstrecke.engine.learning.answers import Answers
from datenstrecke.engine.learning.columns import Preparation
from datenstrecke.engine.learning.fitting import recipe_fit
from datenstrecke.engine.learning.inputs import sample_take
from datenstrecke.engine.learning.model import Model
from datenstrecke.engine.learning.recipe import Member, Recipe
from datenstrecke.engine.learning.trees import Tree, tree_read

WRONG = "__wrong"
MOST = 50_000
"""More rows make the tree slower and not better, because it has eight leaves at most."""


def mistakes_find(answers: Answers, frame: pl.DataFrame) -> Tree | None:
    """Segments of the rows with the share of wrong predictions, or for a regression with the average error."""
    model = answers.model
    marked = sample_take(frame.with_columns(pl.Series(WRONG, answers.wrong)), MOST)
    if marked[WRONG].n_unique() < 2:
        return None
    task: Task = "regression" if model.task == "regression" else "classification"
    kind = "Regressor" if task == "regression" else "Classifier"
    # A segment of a few rows would only repeat the chance.
    params = {"max_depth": 3, "min_samples_leaf": max(marked.height // 50, 10), "random_state": 0}
    member = Member(name="mistakes", estimator=f"sklearn.tree.DecisionTree{kind}", params=params)
    # What a column is read as counts here as well. How it becomes a number does not, or nobody could read the rules.
    read = {column.name: Preparation(kind=column.kind) for column in model.columns(marked.schema)}
    recipe = Recipe(target=WRONG, features=model.features, members=[member], prepare=read)
    schema = {name: str(marked.schema[name]) for name in model.features}
    fitted = recipe_fit(recipe, marked, task)
    return tree_read(Model(fitted, model.features, WRONG, schema=schema, recipe=recipe))
