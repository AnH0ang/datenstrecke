from typing import Any, Literal

import polars as pl
from polars.exceptions import PolarsError
from pydantic import Field

from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.learning.forecasting.known import known_complete
from datenstrecke.engine.learning.forecasting.panel import Panel, panel_build
from datenstrecke.engine.learning.forecasting.predicting import forecast_make
from datenstrecke.engine.learning.forecasting.report import key_said, lines_draw
from datenstrecke.engine.questions.base import BaseQuestion, model_open
from datenstrecke.engine.statistics import scalar
from datenstrecke.engine.workspace import Workspace

CHOICES = 20


class ShowForecast(BaseQuestion):
    """How does one series go on after the last value that a version has seen, and what if the plans were others?"""

    type: Literal["forecast"] = "forecast"
    key: list[str] = Field(default=[], description="The values that name the series. Empty for a single one")
    plans: dict[str, list[bool | float | str | None]] = Field(
        default={}, description="Column that is known in advance to a value for each step to come"
    )

    def answer(self, workspace: Workspace) -> dict[str, Any]:
        model = model_open(workspace, self.node, self.fingerprint)
        if model.timeline is None or model.sample is None:
            raise StepError(
                f"{self.node} says nothing about series. A train_forecast transform makes a model that does"
            )
        timeline = model.timeline
        panel, assumed = known_complete(self.chosen(panel_build(timeline, model.sample)), timeline.horizon, assume=True)
        usual = forecast_make(model, panel, timeline.horizon)
        planned = self.planned(panel) if self.plans else panel
        drawn = lines_draw(planned, forecast_make(model, planned, timeline.horizon), most=1)
        line = drawn.pop("lines")[0].model_dump()
        before = lines_draw(panel, usual, most=1)["lines"][0].predicted if self.plans else []
        return {**drawn, **line, "usual": before, "known": self.known(planned, assumed)}

    def chosen(self, panel: Panel) -> Panel:
        """The part of the panel with the series that was asked for."""
        if not panel.timeline.series:
            return panel
        named = [key_said(row, panel.timeline.series) for row in panel.keys.iter_rows(named=True)]
        if self.key not in named:
            raise DefinitionError(f"The version has seen no series {', '.join(self.key)}", field="key")
        return panel.only(named.index(self.key))

    def planned(self, panel: Panel) -> Panel:
        """The panel with other values for the steps to come."""
        timeline, rows = panel.timeline, panel.rows
        first = panel.origin + timeline.gap + 1
        for name, values in self.plans.items():
            if name not in timeline.known:
                raise DefinitionError(f"{name} is not known in advance", field=f"plans.{name}")
            if len(values) != timeline.horizon:
                said = timeline.pace.said(timeline.horizon)
                raise DefinitionError(f"Give {name} a value for each of the {said}", field=f"plans.{name}")
            try:
                typed = pl.Series(name, values, strict=False).cast(rows.schema[name])
            except PolarsError as error:
                message = f"These are no values for {name}, which is {rows.schema[name]}"
                raise DefinitionError(message, field=f"plans.{name}") from error
            column = rows[name]
            column = pl.concat([column.head(first), typed, column.slice(first + timeline.horizon)])
            rows = rows.with_columns(column.alias(name))
        return panel.over(rows)

    def known(self, panel: Panel, assumed: list[str]) -> list[dict[str, Any]]:
        """The columns whose values somebody can plan, with what they are now."""
        timeline = panel.timeline
        first = panel.origin + timeline.gap + 1
        found = []
        for name in timeline.known:
            column, dtype = panel.rows[name], panel.rows.schema[name]
            texts = dtype in (pl.String, pl.Categorical, pl.Enum)
            choices = column.drop_nulls().unique().sort().cast(pl.String).head(CHOICES).to_list() if texts else []
            found.append(
                {
                    "name": name,
                    "type": str(dtype),
                    "values": [scalar(value) for value in column.slice(first, timeline.horizon)],
                    "assumed": name in assumed,
                    "choices": choices,
                }
            )
        return found
