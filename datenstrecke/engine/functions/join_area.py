import json
import re
from collections.abc import Sequence
from itertools import pairwise
from typing import Any

import polars as pl

from datenstrecke.engine.errors import StepError
from datenstrecke.engine.functions.pairs import Kept, pairs_join

EDGE = pl.List(pl.Struct(dict.fromkeys(("x1", "y1", "x2", "y2"), pl.Float64)))


def join_area(
    frame: pl.LazyFrame,
    other: pl.LazyFrame,
    *,
    at: Sequence[str],
    area: str,
    how: Kept = "left",
    suffix: str = "_right",
) -> pl.LazyFrame:
    """Join each place to the areas it lies in. `at` are latitude and longitude, `area` holds polygons as text."""
    rows, others = frame.with_row_index("__row"), other.with_row_index("__other")
    places = rows.select("__row", pl.col(at[0]).alias("y"), pl.col(at[1]).alias("x")).drop_nulls()
    edges = (
        others.select("__other", pl.col(area).map_elements(edges_read, return_dtype=EDGE).alias("edge"))
        .explode("edge")
        .unnest("edge")
    )
    low, high = pl.min_horizontal("y1", "y2"), pl.max_horizontal("y1", "y2")
    edges = edges.with_columns(low.alias("low"), high.alias("high"))
    # A place is inside when a line from it to the east crosses the outlines an odd number of times.
    crossing = pl.col("x1") + (pl.col("y") - pl.col("y1")) / (pl.col("y2") - pl.col("y1")) * (
        pl.col("x2") - pl.col("x1")
    )
    pairs = (
        places.join_where(edges, pl.col("y") >= pl.col("low"), pl.col("y") < pl.col("high"))
        .filter(pl.col("x") < crossing)
        .group_by("__row", "__other")
        .len("crossings")
        .filter(pl.col("crossings") % 2 == 1)
        .select("__row", "__other")
    )
    return pairs_join(rows, others, pairs, how, suffix)


def edges_read(text: str) -> list[dict[str, float]]:
    """The edges of a polygon or a multipolygon, holes included, from GeoJSON or WKT."""
    try:
        return [
            {"x1": start[0], "y1": start[1], "x2": end[0], "y2": end[1]}
            for ring in (rings_json(json.loads(text)) if text.lstrip().startswith("{") else rings_wkt(text))
            for start, end in pairwise(ring)
        ]
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise StepError(f"{text[:40]} is not a polygon as GeoJSON or WKT") from error


def rings_json(shape: dict[str, Any]) -> list[list[list[float]]]:
    shape = shape.get("geometry") or shape
    if shape["type"] not in ("Polygon", "MultiPolygon"):
        raise ValueError(shape["type"])
    parts = shape["coordinates"] if shape["type"] == "MultiPolygon" else [shape["coordinates"]]
    return [ring for part in parts for ring in part]


def rings_wkt(text: str) -> list[list[list[float]]]:
    if "POLYGON" not in text.upper():
        raise ValueError(text)
    return [[[*map(float, point.split())] for point in ring.split(",")] for ring in re.findall(r"\(([^()]+)\)", text)]
