import polars as pl


def list_days(sales: pl.LazyFrame, shops: pl.LazyFrame, products: pl.LazyFrame, *, ahead: int) -> pl.LazyFrame:
    """One row for each shop, product and day, until some days after the last sale."""
    first, last = pl.col("day").min(), pl.col("day").max()
    days = sales.select(pl.date_ranges(first, last.dt.offset_by(f"{ahead}d")).alias("day")).explode("day")
    return (
        shops.join(products, how="cross")
        .join(days, how="cross")
        .filter(pl.col("day") >= pl.col("opened_on"))
        .with_columns((pl.col("open_on_sundays") | (pl.col("day").dt.weekday() < 7)).alias("open"))
        .select("shop", "surroundings", "product", "day", "open")
    )
