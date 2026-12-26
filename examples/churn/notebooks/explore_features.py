import marimo

app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo

    import datenstrecke as ds

    return ds, mo


@app.cell
def _(mo):
    mo.md("# Who churns?")
    return


@app.cell
def _(ds):
    features = ds.dataset("features").collect()
    features
    return (features,)


@app.cell
def _(features):
    import polars as pl

    features.group_by("plan").agg(pl.len().alias("customers"), pl.col("churned").mean().alias("churn_rate"))
    return


if __name__ == "__main__":
    app.run()
