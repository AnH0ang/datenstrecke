"""Models that say how series go on: how they are chosen and measured, and what they make of gaps and plans."""

import importlib.util
import sys
from datetime import date, datetime, timedelta
from typing import Any

import numpy as np
import polars as pl
import pytest

from datenstrecke.core.exceptions import DefinitionError, StepError
from datenstrecke.core.expressions import Context
from datenstrecke.learning.answers import Answers
from datenstrecke.learning.forecasting import single
from datenstrecke.learning.forecasting.calendars import calendar_build
from datenstrecke.learning.forecasting.forecasters import FORECASTERS
from datenstrecke.learning.forecasting.paces import pace_guess
from datenstrecke.learning.forecasting.panel import panel_build
from datenstrecke.learning.forecasting.timeline import Timeline
from datenstrecke.learning.forecasting.training import Training
from datenstrecke.learning.model import Model, ModelManifest
from datenstrecke.learning.notebook import notebook_write
from datenstrecke.learning.report import Report
from datenstrecke.projects.tests.folders import Folder
from datenstrecke.registry.questions import BaseQuestion
from datenstrecke.snapshots.manifest import Manifest
from datenstrecke.transforms import Execution
from datenstrecke.transforms.train_forecast import TrainForecast

DAYS = 150
FIRST = date(2026, 1, 5)
SALES = (
    "datasets:\n  sales: {connection: files, path: sales.parquet}\n  plan: {connection: files, path: plan.parquet}\n"
    "transforms:\n"
)
FIELDS = "target: amount, time: day, series: [shop], horizon: 7, known: [offer], algorithms: [linear]"


def learn(fields: str = FIELDS) -> str:
    return f"  learn: {{type: train_forecast, inputs: {{data: sales}}, outputs: {{model: m}}, {fields}}}\n"


def go(inputs: str = "", fields: str = "") -> str:
    return f"  go: {{type: forecast, inputs: {{model: m, data: sales{inputs}}}, outputs: {{data: p}}{fields}}}\n"


def sales(days: int = DAYS) -> pl.DataFrame:
    """Two shops that sell more on weekends and with an offer. The second one is ten times as large."""
    random, parts = np.random.default_rng(3), []
    calendar = [FIRST + timedelta(days=at) for at in range(days)]
    for shop, size in {"harbour": 20, "mall": 200}.items():
        offer = random.random(days) < 0.2
        weekend = np.array([day.weekday() >= 5 for day in calendar])
        amount = size * (1 + 0.5 * weekend + 0.4 * offer) + random.normal(0, size * 0.03, days)
        parts.append(pl.DataFrame({"shop": [shop] * days, "day": calendar, "offer": offer, "amount": amount}))
    return pl.concat(parts)


@pytest.fixture
def shops(lab: Folder) -> Folder:
    """What was sold until a week ago, and the offers of the last week."""
    last = FIRST + timedelta(days=DAYS - 7)
    rows = sales()
    rows.filter(pl.col("day") < last).write_parquet(lab.root / "data/sales.parquet")
    rows.filter(pl.col("day") >= last).drop("amount").write_parquet(lab.root / "data/plan.parquet")
    return lab


def built(folder: Folder, transforms: str, targets: list[str]) -> dict[str, Manifest]:
    folder.write("flows/main.yaml", SALES + transforms)
    assert folder.check().diagnostics == []
    assert "failed" not in folder.build(targets).values()
    found = {name: folder.local().store().manifest_get(name, folder.local().current()[name]) for name in targets}
    return {name: manifest for name, manifest in found.items() if manifest}


class Notes:
    """Stands in for MLflow, and keeps the model that it gets."""

    model: Model

    def model_log(self, *, model: Model, **_: Any) -> ModelManifest:
        self.model = model
        return ModelManifest(uri="", version="1", run_id="", task=model.task, target="y", features=[])


def fitted(rows: pl.DataFrame, **fields: Any) -> tuple[Model, Report]:
    """A model without a project around it."""
    given = {"target": "y", "time": "t", "horizon": 4, "algorithms": ["naive"], **fields}
    transform = TrainForecast.model_validate({"outputs": {"model": "m"}, **given})
    notes: Any = Notes()
    found = transform.run(Execution(Context(FIRST), {"data": rows.lazy()}, notes, {}))["model"]
    assert found.report
    return notes.model, found.report


def series(times: Any, values: Any = None) -> pl.DataFrame:
    return pl.DataFrame({"t": times, "y": [float(at) for at in range(len(times))] if values is None else values})


def test_offers_and_weekends_are_learned_for_shops_of_any_size(shops: Folder) -> None:
    found = built(shops, learn() + go(", future: plan"), ["m", "p"])
    model, truth = found["m"], sales()
    assert model.model
    assert model.report
    assert model.report.forecast
    assert (model.model.task, model.model.features) == ("forecasting", ["day", "shop", "offer"])
    assert next(iter(model.metrics)) == "mase"
    assert model.metrics["mase"] < 0.4
    # The simple ways are measured as well, but nobody asked to choose one of them.
    assert [entry.name for entry in model.report.leaderboard] == ["linear", "seasonal_naive", "naive"]
    rows = shops.frame("p").collect()
    assert rows.columns == ["shop", "day", "prediction", "prediction_low", "prediction_high"]
    assert rows.schema["day"] == pl.Date
    assert rows["day"].unique().sort().to_list() == [FIRST + timedelta(days=DAYS - 7 + at) for at in range(7)]
    beside = rows.join(truth, on=["shop", "day"])
    assert beside.height == 14
    assert ((beside["prediction"] - beside["amount"]).abs() / beside["amount"]).max() < 0.15
    assert beside.select(pl.col("amount").is_between("prediction_low", "prediction_high").mean()).item() > 0.7


def test_the_last_backtest_only_measures_when_there_is_something_to_choose(shops: Folder) -> None:
    several = FIELDS.replace("[linear]", "[linear, theta]")
    report = built(shops, learn(several), ["m"])["m"].report
    assert report
    assert report.forecast
    assert [window.choosing for window in report.forecast.windows] == [True, True, False]
    assert [(window.start, window.end) for window in report.forecast.windows] == [
        ("2026-05-07", "2026-05-13"), ("2026-05-14", "2026-05-20"), ("2026-05-21", "2026-05-27"),
    ]  # fmt: skip
    # Whoever was better in the first two is the model, and the third one says how good it is.
    assert report.leaderboard[0].name == "linear"
    assert len(report.leaderboard[0].folds) == 2
    assert [score.key for score in report.forecast.scores] == [["mall"], ["harbour"]]
    assert [score.step for score in report.forecast.steps] == list(range(1, 8))


def test_the_picture_goes_on_into_the_future(shops: Folder) -> None:
    report = built(shops, learn(), ["m"])["m"].report
    assert report
    assert report.forecast
    found = report.forecast
    assert (found.times[found.ahead], len(found.times) - found.ahead) == ("2026-05-28", 7)
    mall, harbour = found.lines
    assert (mall.key, harbour.key) == (["mall"], ["harbour"])
    for line in found.lines:
        assert {len(values) for values in (line.actual, line.predicted, line.low, line.high)} == {len(found.times)}
        assert None not in line.predicted[found.ahead - 21 :]
        assert line.actual[found.ahead :] == [None] * 7
    # Nobody wired the offers of the coming week, so the picture repeats the ones of the last week.
    assert found.assumed == ["offer"]


def test_a_forecast_asks_for_what_is_known_in_advance(shops: Folder) -> None:
    built(shops, learn() + go(), ["m"])
    assert shops.build(["p"])["go"] == "failed"
    rows, plan = (pl.read_parquet(shops.root / f"data/{name}.parquet") for name in ("sales", "plan"))
    model = model_of(shops)
    with pytest.raises(StepError, match="offer is known in advance, so the forecast needs the values for the 7 days"):
        model.forecast(rows)
    wired = model.forecast(rows, plan)
    # Rows without a value in the target say the same.
    assert model.forecast(pl.concat([rows, plan], how="diagonal")).equals(wired)
    # What is the same for every shop need not name them.
    shared = plan.filter(pl.col("shop") == "mall").drop("shop")
    assert model.forecast(rows, shared).height == 14
    # The offer moves the forecast by about as much as it moves the sales.
    without, with_ = (
        model.forecast(rows, plan.with_columns(offer=pl.lit(value)))["prediction"] for value in (False, True)
    )
    assert (with_ / without).min() > 1.2


def model_of(folder: Folder) -> Model:
    local = folder.local()
    manifest = local.store().manifest_get("m", local.current()["m"])
    assert manifest
    assert manifest.model
    return local.tracker().model_load(manifest.model, manifest.metrics, local.store().sample_get(manifest))


def test_what_comes_later_changes_no_forecast(shops: Folder) -> None:
    built(shops, learn(FIELDS.replace("[linear]", "[linear, lightgbm, ets]") + ", blend: true"), ["m"])
    model, rows = model_of(shops), pl.read_parquet(shops.root / "data/sales.parquet")
    assert model.timeline
    panel = panel_build(model.timeline, rows)
    cut = panel.origin - 10
    other = rows.with_columns(
        pl.when(pl.col("day") > FIRST + timedelta(days=cut)).then(1e6).otherwise("amount").alias("amount")
    )
    said = [
        training.answer(recipe, [cut])[0].rows["prediction"]
        for training in (Training(panel, {}, 0), Training(panel_build(model.timeline, other), {}, 0))
        if (recipe := model.recipe)
    ]
    assert said[0].equals(said[1])


def test_an_evaluation_forecasts_each_week_since_the_training(shops: Folder) -> None:
    judge = "  judge: {type: evaluate, inputs: {model: m, data: sales}, outputs: {evaluation: e}, groups: [shop]}\n"
    found = built(shops, learn() + judge, ["m", "e"])["e"]
    assert found.report
    assert [item.code for item in found.report.warnings] == ["seen_rows"]
    # Two and a half weeks later.
    sales(DAYS + 10).write_parquet(shops.root / "data/sales.parquet")
    shops.build(["e"])
    again = shops.local().store().manifest_get("e", shops.local().current()["e"])
    assert again
    assert again.report
    assert again.report.forecast
    assert again.report.warnings == []
    windows = [(window.start, window.end) for window in again.report.forecast.windows]
    assert windows == [("2026-05-28", "2026-06-03"), ("2026-06-04", "2026-06-10"), ("2026-06-11", "2026-06-13")]
    assert again.report.rows == 2 * 17
    assert again.metrics["mase"] < 0.4
    assert 0.6 < again.metrics["interval_coverage"] <= 1
    assert {group.value for group in again.report.groups[0].groups} == {"harbour", "mall"}


def test_the_largest_errors_of_a_forecast_come_without_reasons(shops: Folder) -> None:
    judge = "  judge: {type: evaluate, inputs: {model: m, data: sales}, outputs: {evaluation: e}}\n"
    built(shops, learn() + judge, ["m", "e"])
    question = {"type": "rows", "node": "e", "fingerprint": shops.local().current()["e"], "limit": 3}
    answer = BaseQuestion.parse(question).answer(shops.workspace())
    assert [row["reasons"] for row in answer["rows"]] == [[], [], []]


def test_versions_are_compared_from_the_same_day_on(shops: Folder) -> None:
    judge = "  judge: {type: evaluate, inputs: {model: m, data: sales}, outputs: {evaluation: e}}\n"
    built(shops, learn() + judge, ["m", "e"])
    first = shops.local().current()["m"]
    sales(DAYS + 14).write_parquet(shops.root / "data/sales.parquet")
    built(shops, learn(FIELDS.replace("linear", "seasonal_naive")) + judge, ["m", "e"])
    second = shops.local().current()["m"]
    versions = [{"node": "m", "fingerprint": fingerprint} for fingerprint in (first, second)]
    question = {"type": "compare", "node": "e", "fingerprint": shops.local().current()["e"], "versions": versions}
    found = BaseQuestion.parse(question).answer(shops.workspace())
    # The first version has not seen the last week, and the second one has. So both forecast it.
    assert found["rows"] == 2 * 7
    linear, repeated = (model["metrics"]["mase"] for model in found["models"])
    assert linear < repeated
    assert [list(model["curves"]) for model in found["models"]] == [[""], [""]]
    built(shops, learn(FIELDS.replace("horizon: 7", "horizon: 5")) + judge, ["m", "e"])
    versions[1]["fingerprint"] = shops.local().current()["m"]
    with pytest.raises(StepError, match="look 7 days and 5 days ahead"):
        BaseQuestion.parse(question).answer(shops.workspace())


def test_forecasts_that_were_written_down_are_measured_as_they_were(shops: Folder) -> None:
    transforms = learn() + (
        "  judge: {type: evaluate, inputs: {model: m, data: plan}, outputs: {evaluation: e}, recorded: true}\n"
    )
    truth = sales().filter(pl.col("day") >= FIRST + timedelta(days=DAYS - 7))
    truth.with_columns(prediction=pl.col("amount") * 1.1).write_parquet(shops.root / "data/plan.parquet")
    found = built(shops, transforms, ["m", "e"])["e"]
    assert found.metrics["mape"] == pytest.approx(0.1)
    assert "mase" not in found.metrics
    assert found.report
    assert found.report.recorded
    assert found.report.forecast
    assert len(found.report.forecast.windows) == 1


def test_a_question_tries_other_plans(shops: Folder) -> None:
    built(shops, learn(), ["m"])

    def ask(**values: Any) -> dict[str, Any]:
        question = {"type": "forecast", "node": "m", "fingerprint": shops.local().current()["m"], **values}
        return BaseQuestion.parse(question).answer(shops.workspace())

    usual = ask(key=["mall"])
    assert (usual["times"][usual["ahead"]], usual["usual"]) == ("2026-05-28", [])
    [offer] = usual["known"]
    assert (offer["name"], offer["type"], offer["assumed"], len(offer["values"])) == ("offer", "Boolean", True, 7)
    always = ask(key=["mall"], plans={"offer": [True] * 7})
    assert always["usual"] == usual["predicted"]
    pairs = list(zip(always["predicted"], usual["predicted"], offer["values"], strict=False))
    assert all(new >= old for new, old, _ in pairs[usual["ahead"] :])
    for values, message in (
        ({"key": ["kiosk"]}, "The version has seen no series kiosk"),
        ({"key": ["mall"], "plans": {"offer": [True]}}, "Give offer a value for each of the 7 days"),
        ({"key": ["mall"], "plans": {"amount": [1] * 7}}, "amount is not known in advance"),
    ):
        with pytest.raises(DefinitionError, match=message):
            ask(**values)


@pytest.mark.parametrize("name", FORECASTERS)
def test_every_algorithm_goes_on(name: str) -> None:
    if not FORECASTERS[name].there:
        pytest.skip(f"{name} is not installed")
    times = pl.date_range(FIRST, FIRST + timedelta(days=69), eager=True)
    values = [50 + 10 * (at % 7 == 5) + at * 0.1 for at in range(70)]
    model, _ = fitted(series(times, values), horizon=7, algorithms=[name], backtests=1)
    assert model.recipe
    assert model.recipe.name == name
    found = model.forecast(series(times, values))
    assert found["prediction"].is_between(45, 75).all()
    assert (found["prediction_low"] <= found["prediction"]).all()


def test_the_best_three_compete_together() -> None:
    times = pl.date_range(FIRST, FIRST + timedelta(days=69), eager=True)
    noise = np.random.default_rng(0).normal(0, 1, 70)
    rows = series(times, [50 + 10 * (at % 7 == 5) + noise[at] for at in range(70)])
    _, report = fitted(rows, algorithms=["linear", "theta", "seasonal_naive"], blend=True, tune={"trials": 2})
    blend = next(entry for entry in report.leaderboard if entry.name == "blend")
    assert {member.name for member in blend.members} == {"linear", "theta", "seasonal_naive"}
    # Only what learns from all series has something to search.
    assert {trial.candidate for trial in report.trials} == {"linear"}


@pytest.mark.parametrize(
    ("times", "every", "after"),
    [
        (pl.date_range(date(2025, 1, 5), date(2025, 6, 1), "1w", eager=True), "week", date(2025, 6, 8)),
        (pl.date_range(date(2024, 1, 1), date(2025, 6, 1), "1mo", eager=True), "month", date(2025, 7, 1)),
        (
            pl.date_range(date(2024, 1, 1), date(2025, 6, 1), "1mo", eager=True).dt.month_end(),
            "month",
            date(2025, 7, 31),
        ),
        (pl.date_range(date(2020, 1, 1), date(2025, 6, 1), "3mo", eager=True), "quarter", date(2025, 7, 1)),
        (pl.date_range(date(2005, 1, 1), date(2025, 6, 1), "1y", eager=True), "year", date(2026, 1, 1)),
        (
            pl.datetime_range(datetime(2026, 1, 1), datetime(2026, 1, 1, 8), "15m", eager=True),
            "15_minutes",
            datetime(2026, 1, 1, 8, 15),
        ),
    ],
)
def test_the_steps_are_found_in_the_rows(times: pl.Series, every: str, after: Any) -> None:
    model, report = fitted(series(times), horizon=2)
    assert report.forecast
    assert report.forecast.every == every
    assert model.forecast(series(times))["t"][0] == after


def test_the_clock_changes_in_the_middle_of_a_series() -> None:
    begin = datetime(2026, 3, 20)
    times = pl.datetime_range(begin, begin + timedelta(days=9), "1h", eager=True, time_zone="Europe/Berlin")
    model, report = fitted(series(times), horizon=24, algorithms=["linear"], backtests=1)
    assert report.forecast
    assert (report.forecast.every, report.forecast.missing) == ("hour", 0)
    found = model.forecast(series(times))
    assert found.schema["t"] == times.dtype
    assert found["t"][0] == times[-1] + timedelta(hours=1)


def test_days_without_a_row_are_filled_as_asked() -> None:
    rows = series([FIRST + timedelta(days=at) for at in (0, 1, 4, 5)], [1.0, 2, 8, 9])

    def values(missing: str) -> list[float | None]:
        timeline = Timeline(time="t", target="y", horizon=1, every="day", season=1, windows=[4], missing=missing)
        return panel_build(timeline, rows).rows["y"].head(6).to_list()

    assert values("linear") == [1, 2, 4, 6, 8, 9]
    assert values("last") == [1, 2, 2, 2, 8, 9]
    assert values("zero") == [1, 2, 0, 0, 8, 9]
    assert values("empty") == [1, 2, None, None, 8, 9]


def test_filled_days_measure_nothing() -> None:
    times = [FIRST + timedelta(days=at) for at in range(60) if at not in (50, 57)]
    _, report = fitted(series(times), horizon=5)
    assert report.forecast
    # Three times five days, of which two had no row.
    assert sum(round(window.metrics["mae"] > 0) for window in report.forecast.windows) == 3
    model, _ = fitted(series(times), horizon=5, algorithms=["linear"])
    assert Answers.of(model, series(times)).rows["t"].to_list() == [
        FIRST + timedelta(days=at) for at in (55, 56, 58, 59)
    ]


def test_several_rows_of_a_day_need_a_rule() -> None:
    days = [FIRST + timedelta(days=at) for at in range(40)]
    rows = pl.concat([series(days), series(days)])
    with pytest.raises(StepError, match="Say in `aggregate` how they become one, or name the columns"):
        fitted(rows)
    model, _ = fitted(rows, aggregate="sum")
    assert model.forecast(rows)["prediction"].to_list() == [78.0] * 4


def test_a_gap_leaves_out_the_days_that_nobody_needs() -> None:
    days = [FIRST + timedelta(days=at) for at in range(40)]
    model, report = fitted(series(days), gap=2, algorithms=["linear"])
    assert model.forecast(series(days))["t"].to_list() == [FIRST + timedelta(days=at) for at in (42, 43, 44, 45)]
    assert report.forecast
    assert [score.step for score in report.forecast.steps] == [3, 4, 5, 6]
    assert model.forecast(series(days), horizon=1).height == 1
    with pytest.raises(StepError, match="learned to look 4 days ahead, and not 9"):
        model.forecast(series(days), horizon=9)


def test_history_comes_along_when_asked_for() -> None:
    days = [FIRST + timedelta(days=at) for at in range(40) if at != 20]
    model, _ = fitted(series(days))
    found = model.forecast(series(days), history=True)
    assert found.height == 44
    # A day without a row had no value, whatever the model made of it.
    assert found.filter(pl.col("t") == FIRST + timedelta(days=20))["y"].to_list() == [None]
    assert found["prediction"].null_count() == 40


def test_a_short_history_is_told() -> None:
    days = [FIRST + timedelta(days=at) for at in range(10)]
    with pytest.raises(StepError, match="The history has 10 days, and 1 backtest of 8 days need 16"):
        fitted(series(days), horizon=8)
    with pytest.raises(StepError, match="or choose fewer backtests"):
        fitted(series(days), horizon=2, backtests=9)
    _, report = fitted(series(days), algorithms=["naive", "linear"])
    assert report.forecast
    assert len(report.forecast.windows) == 1
    assert "one_backtest" in [found.code for found in report.warnings]


def test_a_hole_in_the_history_measures_nothing() -> None:
    days = [FIRST + timedelta(days=at) for at in range(60) if not 44 <= at < 56]
    _, report = fitted(series(days), horizon=4)
    assert report.forecast
    assert [window.start for window in report.forecast.windows] == ["2026-03-02"]


def test_an_algorithm_that_fails_is_left_out(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*_: Any) -> None:
        raise RuntimeError("no memory left")

    monkeypatch.setitem(single.SINGLE, "theta", fail)
    days = [FIRST + timedelta(days=at) for at in range(40)]
    _, report = fitted(series(days), algorithms=["theta", "linear"])
    assert "theta" not in [entry.name for entry in report.leaderboard]
    with pytest.raises(StepError, match="No algorithm could learn from these rows"):
        fitted(series(days), algorithms=["theta"])


def test_findings_say_what_the_rows_lack() -> None:
    days = [FIRST + timedelta(days=at) for at in range(60)]
    old = pl.DataFrame({"t": days[:20], "k": "old", "y": 5.0})
    new = pl.DataFrame({"t": days[-5:], "k": "new", "y": 7.0})
    gaps = pl.DataFrame({"t": days[::2], "k": "gaps", "y": [float(at % 5) for at in range(30)]})
    rows = pl.concat([old, new, gaps]).with_columns(price=pl.lit(1.5))
    _, report = fitted(rows, series=["k"], known=["price"], algorithms=["naive"], every="day")
    codes = [found.code for found in report.warnings]
    assert codes == ["no_skill", "missing_steps", "ended_series", "short_series", "unused_columns"]


def test_what_was_never_negative_stays_so() -> None:
    days = [FIRST + timedelta(days=at) for at in range(60)]
    falling = [max(100.0 - 2 * at, 0) for at in range(60)]
    model, _ = fitted(series(days, falling), horizon=10, algorithms=["linear"])
    assert (
        model.forecast(series(days, falling)).select(pl.min_horizontal("prediction", "prediction_low").min()).item()
        >= 0
    )
    below = [value - 50 for value in falling]
    model, _ = fitted(series(days, below), horizon=10, algorithms=["linear"])
    assert model.forecast(series(days, below))["prediction"].max() < 0


def test_a_series_that_nobody_has_seen_is_forecast_as_well() -> None:
    days = [FIRST + timedelta(days=at) for at in range(80)]
    rows = pl.concat(
        [
            series(days, [size * (1 + (at % 7 == 0)) for at in range(80)]).with_columns(k=pl.lit(size))
            for size in (3.0, 50.0)
        ]
    )
    model, _ = fitted(rows, series=["k"], horizon=7, algorithms=["linear"])
    other = series(days, [900.0 * (1 + (at % 7 == 0)) for at in range(80)]).with_columns(k=pl.lit(900.0))
    found = model.forecast(other)["prediction"]
    assert found.max() == pytest.approx(1800, rel=0.1)
    assert found.median() == pytest.approx(900, rel=0.1)


def test_holidays_count_with_the_days_around_them() -> None:
    pytest.importorskip("holidays")
    days = pl.date_range(date(2025, 12, 23), date(2025, 12, 27), eager=True).alias("t")
    timeline = Timeline(time="t", target="y", horizon=1, every="day", holidays=["DE", "US"])
    found = calendar_build(timeline, days)
    assert found["t (holidays)"].to_list() == [0, 0, 1, 1, 0]
    assert found["t (holidays just after)"].to_list() == [0, 1, 1, 0, 0]
    months = pl.date_range(date(2026, 4, 1), date(2026, 6, 1), "1mo", eager=True).alias("t")
    counted = calendar_build(timeline.model_copy(update={"every": "month", "holidays": ["DE"]}), months)
    # Good Friday, Easter Monday; Labour Day, Ascension Day, Whit Monday; nothing in June.
    assert counted["t (holidays)"].to_list() == [2, 3, 0]


USUAL = "target: amount"
WRONG = go().replace("data: sales", "data: plan")


@pytest.mark.parametrize(
    ("fields", "field", "message"),
    [
        ("target: shop, time: day", "target", "shop is String and no number"),
        (f"{USUAL}, time: shop", "time", "shop is String. A forecast needs a date or a time"),
        (f"{USUAL}, time: day, every: hour", "every", "day holds dates, so a day is the smallest step"),
        (f"{USUAL}, time: day, series: [shpo]", "series", "Column shpo not found. Did you mean shop?"),
        (f"{USUAL}, time: day, metric: maes", "metric", "There is no metric maes for a forecast. Did you mean mae?"),
        (f"{USUAL}, time: day, holidays: [XX]", "holidays", "There are no holidays for XX."),
        (f"{USUAL}, time: day, known: [day]", "", "day can have one role only"),
        (f"{USUAL}, time: day, tune: {{space: {{alpha: {{float: [1, 2]}}}}}}", "tune.space", "Each algorithm has a"),
    ],
)
def test_a_wrong_definition_is_told(shops: Folder, fields: str, field: str, message: str) -> None:
    shops.write("flows/main.yaml", SALES + learn(f"horizon: 7, {fields}"))
    [found] = shops.check().diagnostics
    assert found.message.startswith(message)
    assert (found.field or "").endswith(field)


@pytest.mark.parametrize(
    ("transforms", "message"),
    [
        (learn() + go(fields=", horizon: 9"), "The model learned to look 7 steps ahead"),
        (learn() + go().replace("type: forecast", "type: predict"), "This model says how series go on"),
        (learn() + WRONG, "Column amount not found"),
        (
            "  learn: {type: train, inputs: {data: sales}, outputs: {model: m}, target: amount, "
            "estimator: sklearn.linear_model.Ridge}\n" + go(),
            "This model says something about single rows",
        ),
    ],
)
def test_models_are_asked_by_the_right_transform(shops: Folder, transforms: str, message: str) -> None:
    shops.write("flows/main.yaml", SALES + transforms)
    [found] = shops.check().diagnostics
    assert found.message.startswith(message)


def test_a_single_row_is_no_question_for_a_forecast(shops: Folder) -> None:
    built(shops, learn(), ["m"])
    question = {"type": "score", "node": "m", "fingerprint": shops.local().current()["m"], "row": {"shop": "mall"}}
    with pytest.raises(StepError, match="says how series go on"):
        BaseQuestion.parse(question).answer(shops.workspace())


def test_the_step_is_guessed_from_most_rows() -> None:
    working = [day for at in range(30) if (day := FIRST + timedelta(days=at)).weekday() < 5]
    assert pace_guess(series(working), "t", []) == "day"
    both = pl.concat([series(working).with_columns(k=pl.lit(name)) for name in "ab"])
    assert pace_guess(both, "t", ["k"]) == "day"


def test_the_notebook_trains_the_same_model(shops: Folder, monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("marimo")
    copy = "  copy: {type: sync, inputs: {data: sales}, outputs: {data: kept}}\n"
    several = learn(FIELDS.replace("[linear]", "[linear, theta, naive]") + ", blend: true").replace(
        "data: sales", "data: kept"
    )
    manifest = built(shops, copy + several, ["m"])["m"]
    assert manifest.model
    text = notebook_write("m", manifest.model).replace("model.forecast(rows)", "model.forecast(rows, plan)")
    text = text.replace(
        "    training = begin(rows)", '    plan = pl.read_parquet("data/plan.parquet")\n    training = begin(rows)'
    )
    shops.write("notebooks/again.py", text)
    monkeypatch.chdir(shops.root)
    spec = importlib.util.spec_from_file_location("again", shops.root / "notebooks/again.py")
    assert spec
    assert spec.loader
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "again", module)
    spec.loader.exec_module(module)
    again = dict(module.app.run()[1])["model"]
    rows, plan = (pl.read_parquet(shops.root / f"data/{name}.parquet") for name in ("sales", "plan"))
    own = model_of(shops).forecast(rows, plan)
    assert again.forecast(rows, plan)["prediction"].equals(own["prediction"])
