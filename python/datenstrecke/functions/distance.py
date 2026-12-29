from typing import Literal

import polars as pl

type Unit = Literal["km", "m", "mi"]

RADIUS: dict[str, float] = {"km": 6371.0088, "m": 6_371_008.8, "mi": 3958.7613}
"""The mean radius of the earth."""


def distance(
    latitude: pl.Expr | float,
    longitude: pl.Expr | float,
    to_latitude: pl.Expr | float,
    to_longitude: pl.Expr | float,
    unit: Unit = "km",
) -> pl.Expr:
    """The distance of two places in a straight line over the ground, from coordinates in degrees."""
    north, east, to_north, to_east = (
        (pl.lit(value) if isinstance(value, int | float) else value).radians()
        for value in (latitude, longitude, to_latitude, to_longitude)
    )
    across = ((to_north - north) / 2).sin().pow(2)
    along = north.cos() * to_north.cos() * ((to_east - east) / 2).sin().pow(2)
    return 2 * RADIUS[unit] * (across + along).clip(0, 1).sqrt().arcsin()
