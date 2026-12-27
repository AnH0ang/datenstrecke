from typing import Any, Self

import polars as pl
from sklearn.base import BaseEstimator, RegressorMixin

from datenstrecke import Context, Model


def add_history(days: pl.LazyFrame, holidays: pl.LazyFrame) -> pl.LazyFrame:
    """Add what is known about a day beforehand: the calendar, and the same weekday of the four weeks before."""
    free = holidays.select(pl.col("day").str.to_date(), pl.lit(True).alias("holiday"))
    found = days.join(free, on="day", how="left").with_columns(
        pl.col("holiday").fill_null(False), pl.col("day").dt.weekday().alias("weekday")
    )
    weeks = {f"trips_{week}w": week for week in range(1, 5)}
    for name, week in weeks.items():
        before = days.select("station_id", pl.col("day").dt.offset_by(f"{week}w"), pl.col("trips").alias(name))
        found = found.join(before, on=["station_id", "day"], how="left")
    # A day counts half as much as one that is half a year younger.
    age = (pl.col("day").max() - pl.col("day")).dt.total_days()
    return found.with_columns(
        pl.mean_horizontal(*weeks).alias("trips_usual"), (0.5 ** (age / 180)).alias("recency")
    ).drop(list(weeks)[1:])


def plan_ahead(days: pl.DataFrame, holidays: pl.LazyFrame, ctx: Context, *, horizon: int) -> pl.DataFrame:
    """The days after the last one, with the weather of the last week in the place of a forecast."""
    newest = days["day"].max()
    ctx.logger.info("Planning %s days after %s, in a run for %s", horizon, newest, ctx.run_date)
    recent = days.filter(pl.col("day") > pl.lit(newest).dt.offset_by("-1w"))
    ahead = (
        recent.group_by("station_id", "name", "district", "docks", maintain_order=True)
        .agg(pl.col("temperature", "rain_mm").mean())
        .join(pl.DataFrame({"ahead": range(1, horizon + 1)}), how="cross")
        .with_columns(day=pl.lit(newest) + pl.duration(days="ahead"))
    )
    both = pl.concat([days, ahead.drop("ahead")], how="diagonal_relaxed")
    return add_history(both.lazy(), holidays).filter(pl.col("day") > newest).drop("trips").collect()


class UsualTrips(RegressorMixin, BaseEstimator):
    """Expects the average of the four weeks before."""

    def fit(self, features: pl.DataFrame, labels: pl.Series) -> Self:
        self.average_ = labels.mean()
        return self

    def predict(self, features: pl.DataFrame) -> Any:
        return features["trips_usual"].fill_null(self.average_).to_numpy()


def fit_baseline(train: pl.DataFrame) -> Model:
    """A model without learning, to compare the real one with."""
    features = ["trips_usual"]
    return Model(estimator=UsualTrips().fit(train.select(features), train["trips"]), features=features, target="trips")


def compare(model: Model, baseline: Model, test: pl.DataFrame) -> pl.DataFrame:
    """The mean absolute error of both models on days that neither has seen."""
    error = (pl.col("prediction") - pl.col("trips")).abs().mean()
    errors = [found.predict(test).select(error).item() for found in (model, baseline)]
    return pl.DataFrame({"mae": errors[0], "baseline_mae": errors[1], "share_of_baseline": errors[0] / errors[1]})
