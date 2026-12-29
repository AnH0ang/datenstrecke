"""What `ds.` adds to Polars, for the steps of a project and for exported code."""

import json
from datetime import date
from hashlib import sha256
from pathlib import Path

import polars as pl
import pytest
from polars.testing import assert_frame_equal

import datenstrecke as ds
from datenstrecke.errors import DefinitionError, StepError

TEXTS = pl.LazyFrame({"s": [" Anna  Bo ", "é-1", "", None], "d": ["24.12.2026", "2026-12-25", "soon", None]})
SPOTS = pl.LazyFrame(
    {"spot": ["gate", "tower", "far"], "lat": [52.5163, 52.5208, 48.1], "lon": [13.3777, 13.4094, 11.6]}
)
WEST = "POLYGON ((13.0 52.0, 13.4 52.0, 13.4 53.0, 13.0 53.0, 13.0 52.0))"
SOUTH = '{"type": "Polygon", "coordinates": [[[11, 48], [12, 48], [12, 49], [11, 49], [11, 48]]]}'


def alike(found: pl.LazyFrame, expected: dict) -> None:
    whole = found.collect()
    assert_frame_equal(whole, pl.DataFrame(expected, strict=False), check_dtypes=False, rel_tol=1e-3)


def test_one_expression_for_several_columns() -> None:
    numbers = pl.LazyFrame({"n": [1, 2], 'a "b"': [3, 4], "t": ["x", "y"]})
    found = ds.across(numbers.select("n", 'a "b"'), pl.all(), "{column} * 2", name="twice_{column}")
    alike(found, {"n": [1, 2], 'a "b"': [3, 4], "twice_n": [2, 4], 'twice_a "b"': [6, 8]})
    alike(ds.across(numbers, ["n"], "{column} + 1").select("n"), {"n": [2, 3]})


def test_distances_over_the_ground() -> None:
    way = ds.distance(pl.col("lat"), pl.col("lon"), 52.5163, 13.3777, unit="m").alias("way")
    alike(SPOTS.select(way), {"way": [0, 2202.5, 506_996]})


def test_different_values_that_become_columns() -> None:
    frame = pl.LazyFrame({"id": [*range(600)], "g": ["b", "a", None] * 200})
    assert ds.distinct(frame, "g").to_list() == ["a", "b"]
    with pytest.raises(StepError, match="id has 600 different values, and at most 500 can become columns"):
        ds.distinct(frame, "id")


def test_a_hash_is_the_one_of_everybody_else() -> None:
    hashes = [sha256(f"s{text}".encode()).hexdigest() for text in (" Anna  Bo ", "é-1", "")]
    alike(TEXTS.select(ds.hash_text(pl.col("s"), salt="s")), {"s": [*hashes, None]})
    assert TEXTS.select(ds.hash_text(pl.col("s"))).collect_schema()["s"] == pl.String


def test_a_masked_text_shows_its_ends_only() -> None:
    alike(TEXTS.select(ds.mask_text(pl.col("d"), last=4)), {"d": ["******2026", "******2-25", "****", None]})
    alike(TEXTS.select(ds.mask_text(pl.col("d"), first=1, last=1).head(1)), {"d": ["2********6"]})
    alike(TEXTS.select(ds.mask_text(pl.col("s"), character="$")), {"s": ["$" * 10, "$$$", "", None]})


def test_a_sample_is_the_same_every_time() -> None:
    frame = pl.LazyFrame({"id": range(1_000), "g": ["a"] * 900 + ["b"] * 100})
    first, second = (ds.sample(frame, fraction=0.1, by=["g"], seed=4).collect() for _ in range(2))
    assert first.equals(second)
    assert first["id"].is_sorted()
    assert first["g"].value_counts(sort=True).to_dict(as_series=False) == {"g": ["a", "b"], "count": [90, 10]}
    assert ds.sample(frame, rows=7).collect().height == 7


def test_fields_of_a_text_become_columns() -> None:
    texts = pl.LazyFrame({"j": ['{"a": 1, "b": {"c": "x"}, "d": "2026-01-02"}', '{"a": "no", "e": true}', "{", None]})
    fields = {"a": "Int64", "b.c": "String", "d": "Date", "e": "Boolean"}
    alike(
        ds.unpack(texts, "j", fields, prefix="j_").drop("j"),
        {
            "j_a": [1, None, None, None],
            "j_b_c": ["x", None, None, None],
            "j_d": [date(2026, 1, 2), None, None, None],
            "j_e": [None, True, None, None],
        },
    )


def test_fields_of_a_struct_become_columns() -> None:
    structs = pl.LazyFrame({"j": [{"a": 1, "b": {"c": "x"}}]})
    alike(ds.unpack(structs, "j").select("a"), {"a": [1]})
    found = ds.unpack(structs, "j", {"a": "Float64", "b.c": ""}).drop("j")
    assert found.collect_schema() == {"a": pl.Float64, "b_c": pl.String}
    with pytest.raises(DefinitionError, match="is no struct"):
        ds.unpack(TEXTS, "s")


def test_places_that_are_near() -> None:
    near = ds.join_near(SPOTS, SPOTS, at=["lat", "lon"], to=["lat", "lon"], within=3, keep="all", how="inner")
    alike(
        near.select("spot", "distance", "spot_right"),
        {
            "spot": ["gate", "gate", "tower", "tower", "far"],
            "distance": [0, 2.2025, 2.2025, 0, 0],
            "spot_right": ["gate", "tower", "gate", "tower", "far"],
        },
    )
    others = SPOTS.filter(pl.col("spot") != "gate")
    nearest = ds.join_near(SPOTS, others, at=["lat", "lon"], to=["lat", "lon"])
    alike(nearest.select("spot_right"), {"spot_right": ["tower", "tower", "far"]})


def test_a_file_can_be_joined_with_itself(tmp_path: Path) -> None:
    SPOTS.with_columns(shape=pl.lit(WEST)).sink_parquet(tmp_path / "spots.parquet")

    def spots() -> pl.LazyFrame:
        return pl.scan_parquet(tmp_path / "spots.parquet")

    near = ds.join_near(spots(), spots(), at=["lat", "lon"], to=["lat", "lon"], keep="all")
    fuzzy = ds.join_fuzzy(spots(), spots(), on="spot", to="spot")
    inside = ds.join_area(spots(), spots(), at=["lat", "lon"], area="shape")
    assert [frame.collect().height for frame in (near, fuzzy, inside)] == [9, 3, 5]


def test_the_area_around_a_place() -> None:
    areas = pl.LazyFrame({"area": ["west", "south"], "shape": [WEST, SOUTH]})
    found = ds.join_area(SPOTS, areas, at=["lat", "lon"], area="shape")
    alike(found.select("spot", "area"), {"spot": ["gate", "tower", "far"], "area": ["west", None, "south"]})


def test_areas_are_geojson_or_wkt_and_can_have_holes() -> None:
    ring = [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]]
    hole = [[4, 4], [6, 4], [6, 6], [4, 6], [4, 4]]
    geojson = json.dumps({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring, hole]}})
    wkt = "MULTIPOLYGON (((20 0, 30 0, 30 10, 20 0)), ((0 0, 1 0, 1 1, 0 0)))"
    places = pl.LazyFrame({"lat": [5.0, 5.0, 1.0, 0.5], "lon": [5.0, 2.0, 28.0, 0.7]})
    areas = pl.LazyFrame({"name": ["square", "pair"], "shape": [geojson, wkt]})
    found = ds.join_area(places, areas, at=["lat", "lon"], area="shape").collect()
    inside = [(5.0, None), (2.0, "square"), (28.0, "pair"), (0.7, "square"), (0.7, "pair")]
    assert found.select("lon", "name").rows() == inside


@pytest.mark.parametrize("shape", ["POINT (1 2)", '{"type": "Point", "coordinates": [1, 2]}', "{", "POLYGON ((a b))"])
def test_what_is_no_area_is_said_to_be(shape: str) -> None:
    with pytest.raises(Exception, match="not a polygon"):
        ds.join_area(SPOTS, pl.LazyFrame({"shape": [shape]}), at=["lat", "lon"], area="shape").collect()


def test_texts_that_are_written_alike() -> None:
    places = pl.LazyFrame({"place": ["Opra", "central  STATION", "Zoo", "Opra", None]})
    stations = pl.LazyFrame({"name": ["Central Station", "Opera", "Operetta"]})
    alike(
        ds.join_fuzzy(places, stations, on="place", to="name"),
        {
            "place": ["Opra", "central  STATION", "Zoo", "Opra", None],
            "similarity": [6 / 11, 1, None, 6 / 11, None],
            "name": ["Opera", "Central Station", None, "Opera", None],
        },
    )
    every = ds.join_fuzzy(places, stations, on="place", to="name", keep="all", threshold=0.2, how="inner").collect()
    assert every["name"].to_list() == ["Opera", "Operetta", "Central Station", "Opera", "Operetta"]


def test_what_a_step_imports_is_there() -> None:
    assert all(getattr(ds, name) for name in ds.__all__)
    with pytest.raises(AttributeError, match="has no attribute 'nothing'"):
        ds.nothing  # noqa: B018
