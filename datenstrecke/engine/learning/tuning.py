"""A search for good parameters."""

from collections.abc import Callable
from typing import Any, Self

from pydantic import Field, PositiveInt, model_validator

from datenstrecke.engine.durations import Duration, duration_parse
from datenstrecke.engine.family import BaseSpec, unset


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
    space: dict[str, Space] = Field(
        default={}, exclude_if=unset, description="Empty means the usual values for the estimator"
    )

    @property
    def seconds(self) -> float | None:
        return duration_parse(self.timeout).total_seconds() if self.timeout else None


def space_parse(space: dict[str, dict[str, Any]]) -> dict[str, Space]:
    return {name: Space.model_validate(values) for name, values in space.items()}


def search(
    score: Callable[[dict[str, Any]], float],
    space: dict[str, Space],
    *,
    minimize: bool,
    trials: int,
    seconds: float | None,
    seed: int,
) -> None:
    """Call `score` with parameters from the space, each time with more promising ones."""
    import optuna

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    study = optuna.create_study(
        direction="minimize" if minimize else "maximize", sampler=optuna.samplers.TPESampler(seed=seed)
    )
    study.optimize(
        lambda trial: score({name: values.suggest(trial, name) for name, values in space.items()}),
        n_trials=trials,
        timeout=seconds,
    )
