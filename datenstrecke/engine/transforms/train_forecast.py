import logging
import time
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Annotated, Any, ClassVar, Literal, Self

import polars as pl
from pydantic import Field, NonNegativeInt, PositiveInt, model_validator

from datenstrecke.engine.dataset import Kind
from datenstrecke.engine.errors import DefinitionError, StepError, column_missing, suggest
from datenstrecke.engine.expressions import Context
from datenstrecke.engine.hashing import digest
from datenstrecke.engine.learning.columns import kind_of
from datenstrecke.engine.learning.contest import Contest, metrics_average
from datenstrecke.engine.learning.forecasting.calendars import country_find
from datenstrecke.engine.learning.forecasting.findings import findings_collect
from datenstrecke.engine.learning.forecasting.forecasters import (
    BASELINES,
    FEW,
    FORECASTERS,
    ForecasterName,
    forecaster_options,
    forecasters_check,
)
from datenstrecke.engine.learning.forecasting.paces import Step
from datenstrecke.engine.learning.forecasting.panel import Panel, panel_build
from datenstrecke.engine.learning.forecasting.ranges import range_learn
from datenstrecke.engine.learning.forecasting.report import forecasting_describe, window_measure
from datenstrecke.engine.learning.forecasting.timeline import Aggregate, Missing, Timeline
from datenstrecke.engine.learning.forecasting.training import Training
from datenstrecke.engine.learning.importance import importance_compute
from datenstrecke.engine.learning.interval import ENDS
from datenstrecke.engine.learning.judge import Judge
from datenstrecke.engine.learning.metrics import FORECAST
from datenstrecke.engine.learning.model import ModelSpec
from datenstrecke.engine.learning.recipe import Recipe
from datenstrecke.engine.learning.report import Report
from datenstrecke.engine.learning.tuning import Tune, space_parse
from datenstrecke.engine.steps.code import code_hash
from datenstrecke.engine.transforms.base import BaseTransform, Execution, Outcome, Trial
from datenstrecke.engine.transforms.base_train import MODEL
from datenstrecke.engine.transforms.ports import DATA, Port

SAMPLE = 100_000
"""How many of the last rows are kept beside the model, so that its page can go on with every series."""


@dataclass(frozen=True)
class Preset:
    label: str
    hint: str
    algorithms: list[ForecasterName]
    trials: int = 0
    blend: bool = False


PRESETS = {
    "quick": Preset(
        "Quick",
        "Two algorithms that learn from all series, against the last season. A first answer in seconds",
        ["seasonal_naive", "linear", "lightgbm"],
    ),
    "statistical": Preset(
        "Statistical",
        "What has been used for decades. Each series is looked at alone, so no other column counts",
        ["seasonal_naive", "ets", "arima", "theta", "croston"],
    ),
    "best": Preset(
        "Best",
        "Every algorithm with a search, and the best three together. This can take long",
        [
            "seasonal_naive", "ets", "arima", "theta", "croston", "linear", "random_forest", "lightgbm", "xgboost",
            "catboost",
        ],
        trials=10,
        blend=True,
    ),
}  # fmt: skip


def preset_options() -> list[Any]:
    return [{"value": name, **asdict(preset)} for name, preset in PRESETS.items()]


class TrainForecast(BaseTransform):
    """Learns how one or many series go on. `forecast` then gives their next steps."""

    takes: ClassVar[dict[str, Port]] = {DATA: Port()}
    gives: ClassVar[dict[str, Kind]] = {MODEL: "model"}

    type: Literal["train_forecast"] = "train_forecast"
    target: str = Field(description="The number to forecast")
    time: str = Field(description="The date or the time of a row")
    series: list[str] = Field(
        default=[],
        description="Columns that tell the series apart, such as the shop and the product. Empty is a single series",
    )
    horizon: PositiveInt = Field(description="How many steps to look ahead, such as 14 days")
    every: Step | None = Field(
        default=None, description="How far the steps are apart. Empty finds it out from the rows"
    )
    gap: NonNegativeInt = Field(
        default=0,
        description="Steps between the last known value and the first forecast, for values that arrive late",
    )
    known: list[str] = Field(
        default=[], description="Columns whose values are known for the steps to come, such as a planned promotion"
    )
    observed: list[str] = Field(
        default=[], description="Columns that nobody knows in advance, such as the visitors. Their last values count"
    )
    holidays: list[str] = Field(
        default=[], description="Countries whose holidays count, such as DE, or DE-BY for a part of one"
    )
    aggregate: Aggregate | None = Field(
        default=None, description="How several rows of a step become one. Without it, they are an error"
    )
    missing: Missing = Field(
        default="linear",
        description="What a step without a value gets: a straight line between its neighbours, the last value before "
        "it, zero, or nothing (empty)",
    )
    season: PositiveInt | None = Field(
        default=None, description="After how many steps values are alike. Empty is the usual one, such as 7 days"
    )
    lags: list[PositiveInt] = Field(
        default=[], description="Which of the last values a model for all series sees. 1 is the last one. Empty chooses"
    )
    windows: list[PositiveInt] = Field(
        default=[], description="Over how many of the last steps it sees the mean and the spread. Empty chooses"
    )
    preset: Literal["quick", "statistical", "best"] = Field(
        default="quick",
        description="What is compared, and how long it is searched",
        json_schema_extra=lambda schema: schema.update(options=preset_options()),
    )
    algorithms: list[ForecasterName] = Field(
        default=[],
        description="Compare these instead of the ones of the preset",
        json_schema_extra=lambda schema: schema.update(options=forecaster_options()),
    )
    blend: bool | None = Field(
        default=None, description="Whether the average of the best three competes, too. Empty follows the preset"
    )
    tune: Tune | None = Field(default=None, description="Searches for good parameters of what learns from all series")
    backtests: Annotated[int, Field(ge=1, le=20)] | None = Field(
        default=None,
        description="How many times in the past are forecast to compare and to measure, each one horizon long. The "
        "last one only measures. Empty is 3, or fewer when the history is short",
    )
    metric: str | None = Field(
        default=None,
        description="The metric to choose by. Empty is mase: the error as a multiple of what a series changes from one "
        "season to the next. A function of the project is one, too",
        json_schema_extra={"options": list(FORECAST)},
    )
    interval: Annotated[float, Field(gt=0, lt=1)] | None = Field(
        default=0.9, description="Adds the range that holds the truth in this share of the cases"
    )
    seed: int = 0

    @model_validator(mode="after")
    def apart(self) -> Self:
        roles = [self.target, self.time, *self.series, *self.known, *self.observed]
        if twice := sorted({name for name in roles if roles.count(name) > 1}):
            raise ValueError(f"{', '.join(twice)} can have one role only: target, time, series, known or observed")
        return self

    @property
    def explicit(self) -> bool:
        return self.rebuild != "auto"

    @property
    def measuring(self) -> list[str]:
        """The functions of the project that measure the model."""
        return [self.metric] if self.metric and ":" in self.metric else []

    def code_hash(self, files: Mapping[str, str]) -> str:
        hashes = [code_hash(files, reference) for reference in self.measuring]
        return digest("".join(hashes)) if hashes else ""

    def problems(self) -> list[tuple[str, str]]:
        spaced = self.tune is not None and bool(self.tune.space)
        return [("tune.space", "Each algorithm has a space of its own here")] if spaced else []

    @property
    def timeline(self) -> Timeline:
        """What the definition says. The rows tell the rest."""
        given = self.model_dump(include=set(Timeline.model_fields), exclude_none=True)
        return Timeline.model_validate(given)

    def judge(self, context: Context) -> Judge:
        return Judge.load(context.root, self.metric or FORECAST[0], self.measuring)

    def check(self, trial: Trial) -> dict[str, pl.LazyFrame | ModelSpec]:
        schema, timeline = trial.frames[DATA].collect_schema(), self.timeline
        named = {
            "target": [self.target], "time": [self.time], "series": self.series, "known": self.known,
            "observed": self.observed,
        }  # fmt: skip
        for place, names in named.items():
            for name in names:
                if name not in schema:
                    raise DefinitionError(column_missing(name, schema.names()), field=place)
        if schema[self.time] not in (pl.Date, pl.Datetime):
            message = f"{self.time} is {schema[self.time]}. A forecast needs a date or a time"
            raise DefinitionError(message, field="time")
        if schema[self.time] == pl.Date and self.every and ("minute" in self.every or self.every == "hour"):
            raise DefinitionError(f"{self.time} holds dates, so a day is the smallest step", field="every")
        if not schema[self.target].is_numeric():
            raise DefinitionError(f"{self.target} is {schema[self.target]} and no number", field="target")
        for name in [*self.known, *self.observed]:
            kind_of(name, schema[name], {})
        for code in self.holidays:
            country_find(code)
        forecasters_check(self.algorithms)
        if self.metric and not self.measuring and self.metric not in FORECAST:
            message = f"There is no metric {self.metric} for a forecast{suggest(self.metric, FORECAST)}"
            raise DefinitionError(message, field="metric")
        self.judge(trial.context)
        added = dict.fromkeys(["prediction", *(ENDS if self.interval else [])], "Float64")
        return {MODEL: ModelSpec(target=self.target, features=timeline.needed, added=added, timeline=timeline)}

    def origins(self, panel: Panel) -> list[int]:
        """The steps from which the past is forecast, the oldest first. Each has room for a horizon before it."""
        timeline, pace = panel.timeline, panel.timeline.pace
        room = (panel.origin + 1 - 2 * timeline.gap) // timeline.horizon - 1
        wanted = self.backtests or max(min(3, room), 1)
        if room < wanted:
            needed = (wanted + 1) * timeline.horizon + 2 * timeline.gap
            raise StepError(
                f"The history has {pace.said(panel.origin + 1)}, and {wanted} backtest{'s' if wanted > 1 else ''} of "
                f"{pace.said(timeline.horizon)} need {needed}. Look less far ahead"
                + (", or choose fewer backtests" if wanted > 1 else "")
            )
        found = [panel.origin - timeline.gap - back * timeline.horizon for back in range(wanted, 0, -1)]
        # Where nothing was written down for a whole horizon, nothing says how good a forecast of it is.
        known = [at for at in found if panel.real[:, at + timeline.gap + 1 : at + timeline.ahead + 1].any()]
        if not known:
            raise StepError(f"The last {pace.said(wanted * timeline.horizon)} have no value to measure a forecast by")
        return known

    def chosen(self, panel: Panel) -> list[ForecasterName]:
        if self.algorithms:
            return self.algorithms
        few, seasonal = len(panel.alive) <= FEW, panel.timeline.season > 1
        return [
            name
            for name in PRESETS[self.preset].algorithms
            if FORECASTERS[name].there
            and (few or not FORECASTERS[name].slow)
            and (seasonal or name != "seasonal_naive")
        ]

    def recipe(self, name: ForecasterName) -> Recipe:
        return Recipe(
            target=self.target, features=self.timeline.needed, members=[FORECASTERS[name].member(self.seed)],
            seed=self.seed,
        )  # fmt: skip

    def compete(self, contest: Contest, algorithms: list[ForecasterName]) -> None:
        """Compare the algorithms and, if asked for, the average of the best three of them."""
        trials = self.tune.trials if self.tune else 0 if self.algorithms else PRESETS[self.preset].trials
        ends = time.monotonic() + self.tune.seconds if self.tune and self.tune.seconds else None
        for place, name in enumerate(algorithms):
            algorithm = FORECASTERS[name].algorithm
            # What one algorithm leaves of its time goes to the ones after it.
            seconds = max(ends - time.monotonic(), 1) / (len(algorithms) - place) if ends else None
            space = space_parse(algorithm.space if algorithm else {})
            try:
                contest.enter(self.recipe(name), space, trials, seconds, plain=True)
            except DefinitionError:
                raise
            except Exception as error:
                # One algorithm that fails must not cost the work of the others.
                logging.getLogger("datenstrecke").warning("%s is left out: %s", FORECASTERS[name].label, error)
        if not contest.entries:
            raise StepError("No algorithm could learn from these rows. The log says why")
        best = [entry.members[0] for entry in contest.entries][:3]
        if (PRESETS[self.preset].blend if self.blend is None else self.blend) and len(best) > 1:
            contest.enter(self.recipe(algorithms[0]).model_copy(update={"members": best, "ensemble": "blend"}), {})

    def run(self, execution: Execution) -> dict[str, Outcome]:
        rows = execution.frames[DATA].select(*self.timeline.needed, self.target).collect()
        if rows[self.target].count() == 0:
            raise StepError(f"No row has a value in {self.target}")
        timeline = self.timeline.resolved(rows.drop_nulls([self.time, self.target]))
        panel, judge = panel_build(timeline, rows), self.judge(execution.context)
        log, pace = logging.getLogger("datenstrecke"), timeline.pace
        log.info("%s series, %s, a season of %s", len(panel.alive), pace.said(panel.origin + 1), timeline.season)
        schema = {name: str(rows.schema[name]) for name in timeline.needed}
        training = Training(panel, schema, self.seed)

        origins, algorithms = self.origins(panel), self.chosen(panel)
        competing = len(algorithms) > 1 or self.tune is not None
        # The best of many is also the luckiest one, so the backtest that chose it cannot measure it.
        choosing = origins[:-1] if competing and len(origins) > 1 else origins
        contest = Contest(lambda recipe: training.answer(recipe, choosing), judge, self.seed)
        self.compete(contest, algorithms)
        recipe = contest.winner(self.recipe(algorithms[0]))
        plain = Contest(contest.answer, judge, self.seed)
        for name in BASELINES if timeline.season > 1 else BASELINES[:1]:
            if name not in algorithms:
                plain.enter(self.recipe(name), {})
        board = sorted([*contest.entries, *plain.entries], key=lambda entry: judge.rank(entry.metrics))

        model, answers = training.fit(recipe, panel.origin), training.answer(recipe, origins)
        judged = pl.concat([one.rows for one in answers])
        model.interval = range_learn(self.interval, judged, self.target) if self.interval else None
        folds = [judge.measure(one) for one in answers]
        measuring = folds if choosing == origins else folds[len(choosing) :]
        model.metrics = metrics_average(measuring)
        manifest = execution.tracker.model_log(
            name=self.outputs[MODEL], model=model, frame=rows, tags=execution.tags, metric=judge.metric,
            minimize=judge.minimize, trials=contest.trials, folds=folds,
        )  # fmt: skip
        windows = [
            window_measure(one.rows, panel, choosing=competing and origin in choosing)
            for one, origin in zip(answers, origins, strict=True)
        ]
        report = Report(
            rows=rows.height,
            metric=judge.metric,
            importance=importance_compute(model),
            leaderboard=board,
            trials=contest.trials,
            forecast=forecasting_describe(model, panel, judged, windows),
            warnings=findings_collect(panel, recipe, board, judge, alone=competing and len(origins) == 1),
        )
        for found in report.warnings:
            log.warning(found.message)
        latest, each = rows.sort(self.time, nulls_last=False), max(SAMPLE // len(panel.alive), 1)
        kept = latest.group_by(self.series, maintain_order=True).tail(each) if self.series else latest.tail(each)
        return {MODEL: Outcome(model=manifest, metrics=model.metrics, report=report, sample=kept)}
