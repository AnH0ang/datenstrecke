"""One training: a panel, and the models that learn from it up to different steps."""

from dataclasses import dataclass, field

import polars as pl

from datenstrecke.engine.learning.answers import Answers
from datenstrecke.engine.learning.forecasting.examples import Examples, examples_known
from datenstrecke.engine.learning.forecasting.fitting import estimator_fit, together
from datenstrecke.engine.learning.forecasting.panel import Panel
from datenstrecke.engine.learning.forecasting.predicting import forecast_make
from datenstrecke.engine.learning.forecasting.replaying import truth_known
from datenstrecke.engine.learning.model import Model
from datenstrecke.engine.learning.recipe import Recipe


@dataclass(frozen=True)
class Training:
    panel: Panel
    schema: dict[str, str]
    """The types of the columns, for the version."""
    seed: int
    examples: dict[int, Examples] = field(default_factory=dict)
    """What is learned from, by the last step that is known. Several algorithms learn from the same examples."""

    def fit(self, recipe: Recipe, origin: int) -> Model:
        """A model that knows nothing of what came after a step."""
        timeline = self.panel.timeline
        if together(recipe) and origin not in self.examples:
            self.examples[origin] = examples_known(self.panel.at(origin), self.seed)
        until = self.panel.times.cast(pl.Datetime("us"))[origin]
        return Model(
            estimator=estimator_fit(recipe, self.examples.get(origin)),
            features=timeline.needed,
            target=timeline.target,
            params=recipe.params,
            schema=self.schema,
            recipe=recipe,
            timeline=timeline.model_copy(update={"until": until}),
        )

    def answer(self, recipe: Recipe, origins: list[int]) -> list[Answers]:
        """What the recipe would have forecast from each of the steps, beside what came."""
        horizon, found = self.panel.timeline.horizon, []
        for origin in origins:
            model = self.fit(recipe, origin)
            found.append(Answers(model, truth_known(forecast_make(model, self.panel.at(origin), horizon))))
        return found
