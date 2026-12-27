from typing import TypedDict

import polars as pl
from sklearn.base import BaseEstimator
from sklearn.compose import make_column_transformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder

from datenstrecke import Context


class Periods(TypedDict):
    trips: pl.LazyFrame
    tickets: pl.LazyFrame


def number_periods(trips: pl.LazyFrame, tickets: pl.LazyFrame, *, days: int) -> Periods:
    """Count periods back from the last trip. The oldest one is cut off somewhere, so it is left out."""
    newest = trips.select(pl.col("started_at").max().alias("newest"))

    def numbered(frame: pl.LazyFrame, moment: str) -> pl.LazyFrame:
        period = (pl.col("newest") - pl.col(moment)).dt.total_days() // days
        return frame.join(newest, how="cross").with_columns(period.alias("period")).drop("newest")

    used = numbered(trips, "started_at")
    return {"trips": used.filter(pl.col("period") < pl.col("period").max()), "tickets": numbered(tickets, "opened_at")}


def fit_breakdown(features: pl.DataFrame, labels: pl.Series, *, depth: int) -> BaseEstimator:
    """Boosted trees on what a bike is and on what happened to it."""
    encoder = OneHotEncoder(handle_unknown="ignore", sparse_output=False)
    prepare = make_column_transformer((encoder, ["model"]), remainder="passthrough")
    trees = HistGradientBoostingClassifier(max_depth=depth, max_iter=60, learning_rate=0.08, random_state=0)
    return make_pipeline(prepare, trees).fit(features, labels)


def caught_early(rows: pl.DataFrame) -> float:
    """The share of all breakdowns among the tenth of the bikes that looks most at risk."""
    riskiest = rows.sort("probability", descending=True).head(rows.height // 10)
    return riskiest["breaks"].sum() / rows["breaks"].sum()


def plan_workshop(risks: pl.DataFrame, ctx: Context, *, slots: int, threshold: float) -> pl.DataFrame:
    """The bikes with the highest risk, with the day on which they were picked."""
    chosen = risks.filter(pl.col("probability") >= threshold).sort("probability", descending=True).head(slots)
    ctx.logger.info("%s of %s bikes go to the workshop", chosen.height, risks.height)
    return chosen.select(
        pl.lit(ctx.run_date.isoformat()).alias("planned_on"), "bike_id", pl.col("probability").round(3).alias("risk")
    )
