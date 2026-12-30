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
    mo.md("# When do people buy bread?")
    return


@app.cell
def _(ds, pl):
    days = ds.dataset("sales_days").collect().filter(pl.col("sold").is_not_null())
    weekday = pl.col("day").dt.weekday().alias("weekday")
    days.group_by("surroundings", weekday).agg(pl.col("sold").mean().round(1)).sort("weekday").pivot(
        "surroundings", index="weekday"
    )
    return (days,)


@app.cell
def _(mo):
    mo.md("What a promotion brings: the mean sales of a day by the discount.")
    return


@app.cell
def _(days, pl):
    days.group_by("product", "discount").agg(pl.col("sold").mean().round(1)).sort("discount").pivot(
        "discount", index="product"
    )
    return


@app.cell
def _(mo):
    mo.md("The coming days with the widest range. Here a forecast helps the least.")
    return


@app.cell
def _(ds, pl):
    coming = ds.dataset("sales_forecast").collect().filter(pl.col("prediction").is_not_null())
    width = ((pl.col("prediction_high") - pl.col("prediction_low")) / pl.col("prediction")).round(2).alias("width")
    coming.filter(pl.col("prediction") > 5).with_columns(width).sort("width", descending=True).head(20)
    return


if __name__ == "__main__":
    app.run()
