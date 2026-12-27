"""Candidates that are measured on the same rows, so that the best one can be chosen."""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.learning.answers import Answers
from datenstrecke.engine.learning.judge import Judge
from datenstrecke.engine.learning.model import Model
from datenstrecke.engine.learning.recipe import Ensemble, Member, Recipe
from datenstrecke.engine.learning.tuning import Space, search
from datenstrecke.engine.learning.validation import Part


class Trial(BaseModel):
    """One set of parameters that a search tried."""

    candidate: str = ""
    params: dict[str, Any]
    value: float


class Entry(BaseModel):
    """One line of the leaderboard, with the best parameters that were found for it."""

    name: str
    members: list[Member]
    ensemble: Ensemble | None = None
    metrics: dict[str, float]
    folds: list[dict[str, float]]
    trials: int = 1
    seconds: float = 0


def metrics_average(folds: list[dict[str, float]]) -> dict[str, float]:
    """The mean of each metric that every part has."""
    names = [name for name in folds[0] if all(name in fold for fold in folds)]
    return {name: sum(fold[name] for fold in folds) / len(folds) for name in names}


@dataclass
class Contest:
    fit: Callable[[Recipe, pl.DataFrame], Model]
    judge: Judge
    parts: list[Part]
    seed: int
    entries: list[Entry] = field(default_factory=list)
    trials: list[Trial] = field(default_factory=list)

    def enter(
        self,
        recipe: Recipe,
        space: dict[str, Space],
        trials: int = 0,
        seconds: float | None = None,
        *,
        plain: bool = False,
    ) -> None:
        """Measure a recipe, or search for the parameters with which it does best.

        `plain` makes the recipe as it is the first trial, so that a short search cannot make it worse.
        """
        started, found = time.monotonic(), []

        def attempt(params: dict[str, Any]) -> float:
            tried = recipe.tuned(params) if params else recipe
            folds = [self.judge.measure(Answers.of(self.fit(tried, rest), held)) for rest, held in self.parts]
            metrics = metrics_average(folds)
            value = self.judge.value(metrics)
            found.append(
                Entry(name=recipe.name, members=tried.members, ensemble=recipe.ensemble, metrics=metrics, folds=folds)
            )
            if params:
                self.trials.append(Trial(candidate=recipe.name, params=params, value=value))
            return value

        if plain or not trials or not space:
            attempt({})
            trials -= 1
        if trials > 0 and space:
            search(attempt, space, minimize=self.judge.minimize, trials=trials, seconds=seconds, seed=self.seed)
        best = min(found, key=lambda entry: self.judge.rank(entry.metrics))
        best.trials, best.seconds = len(found), time.monotonic() - started
        self.entries.append(best)
        self.entries.sort(key=lambda entry: self.judge.rank(entry.metrics))
        logging.getLogger("datenstrecke").info(
            "%s: %s %.4g (trials: %s, %.0f s)",
            best.name, self.judge.metric, self.judge.value(best.metrics), best.trials, best.seconds,
        )  # fmt: skip

    def winner(self, recipe: Recipe) -> Recipe:
        """The recipe with the members of the best entry."""
        best = self.entries[0]
        return recipe.model_copy(update={"members": best.members, "ensemble": best.ensemble})
