"""Fits what a recipe says on a panel. The result is made of scikit-learn classes only."""

from functools import partial
from typing import Any

from datenstrecke.engine.learning.algorithms import BY_ESTIMATOR
from datenstrecke.engine.learning.ensemble import blend_fit
from datenstrecke.engine.learning.fitting import member_fit
from datenstrecke.engine.learning.forecasting.examples import VALUE, Examples
from datenstrecke.engine.learning.recipe import Member, Recipe


def together(recipe: Recipe) -> list[Member]:
    """The members that learn from all series. The others look at each series alone, and learn when they are asked."""
    return [member for member in recipe.members if ":" not in member.estimator]


def estimator_fit(recipe: Recipe, examples: Examples | None) -> Any:
    """What the members learned together. Without one of them, there is nothing to keep."""
    learning = together(recipe)
    if not learning or examples is None:
        from sklearn.dummy import DummyRegressor

        return DummyRegressor(strategy="constant", constant=0).fit([[0]], [0])
    table, features = examples.table, [name for name in examples.table.columns if name != VALUE]
    fits = {}
    for member in learning:
        algorithm = BY_ESTIMATOR.get(member.estimator)
        prepare = examples.prepared(scaled=bool(algorithm and algorithm.scaled))
        inner = Recipe(target=VALUE, features=features, members=[member], prepare=prepare, seed=recipe.seed)
        fits[member.name] = partial(member_fit, member, inner, task="regression")
    if len(fits) == 1:
        return fits[learning[0].name](table)
    inputs = Recipe(target=VALUE, features=features, members=learning).matrix
    return blend_fit(fits, table, inputs=inputs, target=VALUE)
