"""A search for good parameters."""

from collections.abc import Callable
from typing import Annotated, Any, Self

from pydantic import Field, PositiveInt, model_validator

from datenstrecke.engine.durations import Duration, duration_parse
from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.family import BaseSpec
from datenstrecke.engine.learning.metrics import LOWER
from datenstrecke.engine.tracking import Trial


class Space(BaseSpec):
    """The values that one parameter may take in a search."""

    whole: tuple[int, int] | None = Field(default=None, alias="int")
    real: tuple[float, float] | None = Field(default=None, alias="float")
    choice: list[Any] | None = None
    log: bool = False

    @model_validator(mode="after")
    def one_kind(self) -> Self:
        if sum(value is not None for value in (self.whole, self.real, self.choice)) != 1:
            raise ValueError("Give one of int, float or choice")
        return self

    def suggest(self, trial: Any, name: str) -> Any:
        if self.whole:
            return trial.suggest_int(name, *self.whole, log=self.log)
        if self.real:
            return trial.suggest_float(name, *self.real, log=self.log)
        return trial.suggest_categorical(name, self.choice)


class Tune(BaseSpec):
    trials: PositiveInt = 20
    timeout: Duration | None = None
    space: Annotated[dict[str, Space], Field(min_length=1)]

    def search(
        self, measure: Callable[[dict[str, Any]], dict[str, float]], metric: str, seed: int
    ) -> tuple[dict[str, Any], list[Trial]]:
        """The best parameters and every trial. `measure` gives the metrics of a model with some parameters."""
        import optuna

        def objective(trial: Any) -> float:
            found = measure({name: space.suggest(trial, name) for name, space in self.space.items()})
            if metric not in found:
                raise DefinitionError(f"No metric {metric}. Available: {', '.join(found)}", field="metric")
            return found[metric]

        optuna.logging.set_verbosity(optuna.logging.WARNING)
        study = optuna.create_study(
            direction="minimize" if metric in LOWER else "maximize",
            sampler=optuna.samplers.TPESampler(seed=seed),
        )
        timeout = duration_parse(self.timeout).total_seconds() if self.timeout else None
        study.optimize(objective, n_trials=self.trials, timeout=timeout)
        trials = [Trial(params=trial.params, value=trial.value) for trial in study.trials if trial.value is not None]
        return study.best_params, trials
