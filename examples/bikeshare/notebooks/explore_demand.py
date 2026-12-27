import marimo

app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo
    import polars as pl

    import datenstrecke as ds

    return ds, mo, pl


@app.cell
def _(mo):
    mo.md("# When does the city ride?")
    return


@app.cell
def _(ds, pl):
    trips = ds.dataset("trips_with_weather").collect()
    trips.group_by(pl.col("started_at").dt.hour().alias("hour"), "rider").len().sort("hour", "rider")
    return (trips,)


@app.cell
def _(mo):
    mo.md("Trips by the temperature at their start, in steps of five degrees.")
    return


@app.cell
def _(pl, trips):
    warmth = (pl.col("temperature") // 5 * 5).alias("from_degrees")
    trips.group_by(warmth).agg(pl.len().alias("trips"), pl.col("minutes").mean()).sort("from_degrees")
    return


@app.cell
def _(mo):
    mo.md("The days on which the model was furthest off, out of those that it never saw.")
    return


@app.cell
def _(ds, pl):
    judged = ds.model("demand_model").predict(ds.dataset("demand_test").collect())
    error = (pl.col("prediction") - pl.col("trips")).alias("error")
    judged.select("name", "day", "trips", "prediction", error).sort(pl.col("error").abs(), descending=True).head(20)
    return


if __name__ == "__main__":
    app.run()
