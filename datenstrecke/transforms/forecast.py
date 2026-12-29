from typing import ClassVar, Literal

import polars as pl
from pydantic import Field, PositiveInt

from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.messages import column_missing
from datenstrecke.learning.interval import ENDS
from datenstrecke.learning.model import ModelSpec
from datenstrecke.transforms.base import BaseTransform, Execution, Outcome, Trial
from datenstrecke.transforms.ports import DATA, Port

FUTURE = "future"
"""The port of what is known in advance about the steps to come."""


class Forecast(BaseTransform):
    """Gives the next steps of each series after its last value, with their range."""

    takes: ClassVar[dict[str, Port]] = {"model": Port("model"), DATA: Port(), FUTURE: Port(required=False)}

    type: Literal["forecast"] = "forecast"
    horizon: PositiveInt | None = Field(
        default=None, description="How many steps to look ahead. Empty is as far as the model learned to"
    )
    history: bool = Field(default=False, description="Also keeps the steps before, with their true values")

    def check(self, trial: Trial) -> dict[str, pl.LazyFrame | ModelSpec]:
        model, schema = trial.models.get("model"), trial.frames[DATA].collect_schema()
        if model is None:
            return {}
        timeline = model.timeline
        if timeline is None:
            message = (
                "This model says something about single rows. Use a predict transform, or train it with train_forecast"
            )
            raise DefinitionError(message, field="inputs.model")
        for name in [*timeline.needed, timeline.target]:
            if name not in schema:
                raise DefinitionError(column_missing(name, schema.names()), field=f"inputs.{DATA}")
        if FUTURE in trial.frames:
            coming = trial.frames[FUTURE].collect_schema()
            for name in [timeline.time, *timeline.known]:
                if name not in coming:
                    raise DefinitionError(column_missing(name, coming.names()), field=f"inputs.{FUTURE}")
        if self.horizon and self.horizon > timeline.horizon:
            message = f"The model learned to look {timeline.horizon} steps ahead. Train it with a longer horizon"
            raise DefinitionError(message, field="horizon")
        ends = [name for name in ENDS if name in model.added]
        given = [timeline.target] if self.history else []
        found = {name: schema[name] for name in [*timeline.series, timeline.time]}
        return {DATA: pl.LazyFrame(schema=found | dict.fromkeys([*given, "prediction", *ends], pl.Float64()))}

    def run(self, execution: Execution) -> dict[str, Outcome]:
        model, future = execution.context.models["model"], execution.frames.get(FUTURE)
        found = model.forecast(
            execution.frames[DATA].collect(),
            None if future is None else future.collect(),
            horizon=self.horizon,
            history=self.history,
        )
        return {DATA: Outcome(found.lazy())}
