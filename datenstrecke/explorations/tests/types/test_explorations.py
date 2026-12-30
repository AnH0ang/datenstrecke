import json
import math
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import polars as pl
import pytest

from datenstrecke.core.exceptions import DefinitionError, StepError
from datenstrecke.explorations.types import BaseExploration
from datenstrecke.explorations.types.axis import round_step
from datenstrecke.explorations.types.drawing import Drawing
from datenstrecke.projects.tests.folders import Folder
from datenstrecke.snapshots.statistics import statistics

DAYS = [date(2026, 1, 5), date(2026, 1, 20), date(2026, 3, 2), date(2026, 3, 3), date(2026, 3, 4), None]
FLOW = """\
datasets:
  sales:
    connection: files
    path: sales.parquet
transforms:
  keep:
    type: query
    inputs: {data: sales}
    outputs: {data: kept}
    ops:
      - filter: id > 0
  fit:
    type: train
    inputs: {data: kept}
    outputs: {model: fitted}
    estimator: sklearn.linear_model.LinearRegression
    target: amount
"""


@pytest.fixture
def sales(folder: Folder) -> Folder:
    """A file that is read in place, a snapshot of it, and a model."""
    pl.DataFrame(
        {
            "id": [1, 2, 3, 4, 5, 6],
            "shop": ["Bonn", "Bonn", "Ulm", "Ulm", "Köln", None],
            "amount": [10.0, 20.0, 30.0, 40.0, 500.0, 0.0],
            "stars": [1, 2, 3, 4, 5, 5],
            "paid": [True, True, False, False, True, False],
            "day": DAYS,
            "seen": [datetime(2026, 1, 5, hour) for hour in range(6)],
        }
    ).write_parquet(folder.root / "data/sales.parquet")
    folder.write("flows/main.yaml", FLOW)
    folder.build(["kept"])
    return folder


def explore(folder: Folder, type: str, **values: Any) -> tuple[dict[str, Any], pl.DataFrame]:
    found = BaseExploration.parse({"type": type, **values}).explore(folder.workspace())
    return found.values(), pl.DataFrame() if found.rows is None else found.rows


# ------------------------------------------------------------------ statistics


def test_statistics_describe_the_spread_of_numbers():
    frame = pl.LazyFrame({"n": [0, 1, 2, 3, 100, None], "flag": [0, 0, 0, 0, 0, 1], "word": list("aabbcc")})
    n, flag, word = statistics(frame, 6)
    assert (n.median, n.q25, n.q75, n.zeros, n.outliers, n.nulls) == (2, 1, 3, 1, 1, 1)
    assert n.std == pytest.approx(44.06, abs=0.01)
    # A flag that is nearly always 0 has no spread, so its ones are no outliers.
    assert (flag.zeros, flag.outliers) == (5, None)
    assert (word.median, word.std, word.outliers) == (None, None, None)


def test_statistics_leave_out_what_is_no_number_or_infinite():
    odd = {"nan": math.nan, "high": math.inf, "low": -math.inf}
    frame = pl.LazyFrame({name: [0.0, 1.0, 2.0, 3.0, None, value] for name, value in odd.items()})
    nan, high, low = statistics(frame, 6)
    assert (nan.mean, nan.max, nan.nulls, nan.nans) == (1.5, 3, 1, 1)
    # A mean with an infinite value says nothing, but the other values still have their bins.
    assert (high.mean, high.median, high.min, low.max) == (math.inf, 2, 0, 3)
    for column in (nan, high, low):
        assert [part.count for part in column.histogram if part.count] == [1, 1, 1, 1]


@pytest.mark.parametrize(("days", "bins"), [(1, 0), (2, 2), (14, 14), (20, 20), (21, 20), (90, 20)])
def test_no_two_bins_are_the_same_day(days, bins):
    dates = [date(2026, 1, 1) + timedelta(days=index) for index in range(days)]
    [column] = statistics(pl.LazyFrame({"day": dates}), days)
    labels = [part.label for part in column.histogram]
    assert (len(labels), len(set(labels))) == (bins, bins)
    assert all(part.count for part in column.histogram)
    assert sum(part.count for part in column.histogram) == (days if bins else 0)


def test_a_snapshot_and_a_profile_say_the_same(sales):
    manifest = sales.workspace().snapshot("kept")
    answer, _ = explore(sales, "profile", node="kept")
    assert answer["rows"] == 6
    assert answer["columns"] == [column.model_dump() for column in manifest.output.columns]
    assert explore(sales, "profile", node="sales")[0]["columns"] == answer["columns"]


def test_what_is_infinite_is_null_in_the_answer(folder):
    pl.DataFrame({"n": [1.0, float("inf"), 3.0]}).write_parquet(folder.root / "data/wild.parquet")
    folder.write("flows/main.yaml", "datasets:\n  wild: {connection: files, path: wild.parquet}\n")
    answer, _ = explore(folder, "profile", node="wild")
    (column,) = answer["columns"]
    assert (column["max"], column["mean"], column["min"], column["median"]) == (None, None, 1, 3)
    json.dumps(answer, allow_nan=False)


# ------------------------------------------------------------------ rows and filters


def test_rows_come_in_pages_with_their_total(sales):
    answer, rows = explore(sales, "rows", node="kept", sort="amount", descending=True, offset=2, rows=2)
    assert (answer, rows["id"].to_list()) == ({"offset": 2, "total": 6}, [3, 2])


@pytest.mark.parametrize(
    ("column", "op", "value", "ids"),
    [
        ("amount", "gt", "20", [3, 4, 5]),
        ("amount", "le", "20.0", [1, 2, 6]),
        ("shop", "eq", "Bonn", [1, 2]),
        ("shop", "ne", "Bonn", [3, 4, 5, 6]),
        ("shop", "contains", "ÖL", [5]),
        ("shop", "starts_with", "u", [3, 4]),
        ("shop", "null", "", [6]),
        ("shop", "not_null", "", [1, 2, 3, 4, 5]),
        ("paid", "eq", "true", [1, 2, 5]),
        ("day", "ge", "2026-03-03", [4, 5]),
        ("seen", "lt", "2026-01-05 02:00", [1, 2]),
        ("id", "contains", "3", [3]),
    ],
)
def test_filters_read_their_value_by_the_type_of_the_column(sales, column, op, value, ids):
    _, rows = explore(sales, "rows", node="kept", filters=[{"column": column, "op": op, "value": value}])
    assert rows["id"].to_list() == ids


def test_all_filters_count(sales):
    filters = [{"column": "shop", "op": "eq", "value": "Ulm"}, {"column": "amount", "op": "gt", "value": "30"}]
    answer, rows = explore(sales, "rows", node="kept", filters=filters)
    assert (answer["total"], rows["id"].to_list()) == (1, [4])


def test_a_filter_that_cannot_be_read_is_refused(sales):
    with pytest.raises(DefinitionError, match="'many' does not fit amount, which is of the type Float64"):
        explore(sales, "rows", node="kept", filters=[{"column": "amount", "op": "gt", "value": "many"}])
    with pytest.raises(DefinitionError, match="Did you mean amount"):
        explore(sales, "rows", node="kept", filters=[{"column": "amuont", "op": "null"}])


def test_only_tables_have_rows(sales):
    with pytest.raises(StepError, match="fitted is of the kind model and has no rows to show"):
        explore(sales, "rows", node="fitted")
    with pytest.raises(DefinitionError, match="No dataset nope"):
        explore(sales, "rows", node="nope")


def test_rows_are_the_ones_of_the_current_snapshot(sales):
    sales.replace("flows/main.yaml", "id > 0", "id > 3")
    assert explore(sales, "rows", node="kept")[0]["total"] == 6


# ------------------------------------------------------------------ SQL


def test_a_query_joins_datasets(sales):
    query = "-- the best\nSELECT k.shop, SUM(s.amount) AS total FROM kept k JOIN sales s ON s.id = k.id\nGROUP BY k.shop ORDER BY total DESC LIMIT 1;"  # noqa: E501
    answer, rows = explore(sales, "rows", query=query)
    assert (answer["total"], rows.to_dicts()) == (1, [{"shop": "Köln", "total": 500.0}])


@pytest.mark.parametrize(
    ("query", "read"),
    [
        ("SELECT id AS kept FROM sales", ["sales"]),
        ("SELECT shop FROM kept WHERE id IN (SELECT id FROM sales)", ["sales", "kept"]),
        ("WITH kept AS (SELECT * FROM sales) SELECT * FROM kept", ["sales"]),
        ("SELECT 'kept' AS name, ${run.date} AS day", []),
    ],
)
def test_a_name_that_is_only_a_column_is_no_dataset_that_was_read(sales, query, read):
    asked = BaseExploration.parse({"type": "rows", "query": query})
    assert asked.explore(sales.workspace()).rows is not None
    assert sorted(asked.datasets_read(sales.workspace())) == sorted(read)


def test_a_query_knows_the_variables(sales):
    assert explore(sales, "rows", query="SELECT ${run.date} AS day")[1].item() == date(2026, 12, 26)


@pytest.mark.parametrize(
    "query",
    [
        "SELECT * FROM read_parquet('{path}')",
        "SELECT * FROM \"READ_PARQUET\"('{path}')",
        "SELECT * FROM '{path}'",
        "SELECT * FROM kept, '{path}'",
        "WITH x AS (SELECT * FROM '{path}') SELECT COUNT(*) FROM x",
        "SELECT id FROM kept WHERE id IN (SELECT id FROM '{path}')",
        "SELECT (SELECT MAX(id) FROM '{path}') AS id FROM kept",
        "SELECT id FROM kept WHERE EXISTS (SELECT 1 FROM '{path}')",
        "SELECT id FROM kept UNION ALL SELECT id FROM '{path}'",
    ],
)
def test_a_query_reads_no_files(sales, query):
    with pytest.raises(DefinitionError, match="reads datasets by their names, and no files"):
        explore(sales, "rows", query=query.replace("{path}", str(sales.root / "data/sales.parquet")))
    # Nobody learns from the message whether a file exists.
    with pytest.raises(DefinitionError, match="reads datasets by their names, and no files"):
        explore(sales, "rows", query=query.replace("{path}", str(sales.root / "data/missing.parquet")))


@pytest.mark.parametrize(
    "query",
    [
        "COPY kept TO '{path}'",
        "-- x\nCOPY kept TO '{path}'",
        "/* /* */ SELECT */ COPY kept TO '{path}'",
        "-- x\rSELECT 1\nCOPY kept TO '{path}'",
        "SELECT 1; COPY kept TO '{path}'",
        "EXPLAIN COPY kept TO '{path}'",
        "DROP TABLE kept",
    ],
)
def test_a_query_writes_no_files(sales, query, tmp_path: Path):
    target = tmp_path / "stolen.csv"
    with pytest.raises((DefinitionError, pl.exceptions.PolarsError)):
        explore(sales, "rows", query=query.replace("{path}", str(target)))
    assert not target.exists()


def test_a_query_knows_tables_only(sales):
    with pytest.raises(pl.exceptions.SQLInterfaceError, match="'fitted' was not found"):
        explore(sales, "rows", query="SELECT * FROM fitted")


# ------------------------------------------------------------------ charts


def drawn(answer: dict[str, Any]) -> dict[Any, float]:
    return {(point["x"], point["series"]) if point["series"] else point["x"]: point["y"] for point in answer["points"]}


def test_bars_show_the_largest_categories(sales):
    answer, _ = explore(sales, "chart", node="kept", kind="bar", x="shop", y="amount", measure="sum", limit=2)
    assert (answer["axis"], answer["places"], answer["left_out"], answer["rows"]) == ("category", ["Köln", "Ulm"], 2, 6)
    assert drawn(answer) == {"Köln": 500, "Ulm": 70}


def test_bars_have_a_color_for_each_value(sales):
    answer, _ = explore(sales, "chart", node="kept", kind="bar", x="shop", color="paid")
    assert answer["series"] == ["false", "true"]
    assert drawn(answer) == {("Bonn", "true"): 2, ("Ulm", "false"): 2, ("Köln", "true"): 1, ("null", "false"): 1}


def test_colors_beyond_the_palette_are_one(sales):
    answer, _ = explore(sales, "chart", node="kept", kind="bar", x="stars", color="id")
    assert answer["series"] == ["1", "2", "3", "4", "Other"]
    assert drawn(answer)[(5, "Other")] == 2


@pytest.mark.parametrize("kind", ["bar", "scatter"])
def test_columns_can_have_the_names_of_a_chart(kind):
    frame = pl.LazyFrame({"value": [1, 2], "series": [3.0, 4.0], "x": ["a", "b"]})
    chart = BaseExploration.parse(
        {"type": "chart", "kind": kind, "x": "value", "y": "series", "measure": "sum", "color": "x"}
    )
    answer = (chart.measured if kind == "bar" else chart.scatter)(frame, frame.collect_schema()).model_dump()
    assert drawn(answer) == {(1, "a"): 3, (2, "b"): 4}


def test_a_day_is_the_one_of_the_time_zone():
    moments = pl.Series([datetime(2026, 3, 28, 23, 30), datetime(2026, 3, 30, 12)]).dt.replace_time_zone("UTC")
    frame = pl.LazyFrame({"at": moments.dt.convert_time_zone("Europe/Berlin")})
    chart = BaseExploration.parse({"type": "chart", "kind": "line", "x": "at", "every": "day"})
    answer = chart.measured(frame, frame.collect_schema()).model_dump()
    # Half past eleven in UTC is the next day in Berlin, and the clock changes on that day.
    assert answer["places"] == ["2026-03-29T00:00:00+01:00", "2026-03-30T00:00:00+02:00"]
    assert drawn(answer) == {"2026-03-29T00:00:00+01:00": 1, "2026-03-30T00:00:00+02:00": 1}


def test_a_line_has_a_place_for_every_month(sales):
    answer, _ = explore(sales, "chart", node="kept", kind="line", x="day", every="month")
    assert (answer["axis"], answer["every"]) == ("time", "month")
    assert answer["places"] == ["2026-01-01", "2026-02-01", "2026-03-01"]
    assert drawn(answer) == {"2026-01-01": 2, "2026-03-01": 3}
    # Two months are few enough for days.
    assert explore(sales, "chart", node="kept", kind="line", x="day")[0]["every"] == "day"
    assert explore(sales, "chart", node="kept", kind="line", x="seen")[0]["places"][1] == "2026-01-05T01:00:00"


def test_a_histogram_has_round_bins_or_a_bar_for_each_of_few_values(sales):
    answer, _ = explore(sales, "chart", node="kept", kind="histogram", x="amount", bins=5)
    # The largest value, 500, lies in the last bin.
    assert (answer["places"], answer["step"]) == ([0, 100, 200, 300, 400], 100)
    assert drawn(answer) == {0: 5, 400: 1}
    answer, _ = explore(sales, "chart", node="kept", kind="histogram", x="stars")
    assert (answer["places"], answer["step"], drawn(answer)[5]) == ([1, 2, 3, 4, 5], None, 2)
    # Numbers that are far apart are far apart on the axis as well. Bars stand side by side.
    answer, _ = explore(sales, "chart", node="kept", kind="histogram", x="amount")
    assert (answer["places"][:2], answer["step"]) == ([0, 20], 20)
    answer, _ = explore(sales, "chart", node="kept", kind="bar", x="amount")
    assert answer["places"] == [0, 10, 20, 30, 40, 500]


@pytest.mark.parametrize(("width", "step"), [(250, 200), (0.03, 0.02), (0.04, 0.05), (1, 1), (8, 10), (70_000, 50_000)])
def test_bins_have_round_ends(width, step):
    assert round_step(width) == pytest.approx(step)


def test_boxes_end_where_the_outliers_begin():
    frame = pl.LazyFrame({"kind": ["a"] * 5 + ["b"], "n": [1.0, 2, 3, 4, 100, 7]})
    chart = BaseExploration.parse({"type": "chart", "kind": "box", "x": "kind", "y": "n"})
    answer = chart.boxes(frame, frame.collect_schema()).model_dump()
    assert answer["places"] == ["a", "b"]
    first = answer["points"][0]
    assert [first[key] for key in ("low", "q25", "y", "q75", "high")] == [1, 2, 3, 4, 4]


def test_a_heat_map_has_a_value_for_each_pair_of_places(sales):
    answer, _ = explore(sales, "chart", node="kept", kind="heatmap", x="stars", row="shop", y="amount", measure="sum")
    # Names have the order of a dictionary, not that of the values.
    assert (answer["row_axis"]["axis"], answer["row_axis"]["places"]) == ("category", ["Bonn", "Köln", "Ulm", "null"])
    assert {(point["x"], point["row"]): point["y"] for point in answer["points"]} == {
        (1, "Bonn"): 10,
        (2, "Bonn"): 20,
        (3, "Ulm"): 30,
        (4, "Ulm"): 40,
        (5, "Köln"): 500,
        (5, "null"): 0,
    }
    few, _ = explore(sales, "chart", node="kept", kind="heatmap", x="stars", row="shop", limit=1)
    assert (few["row_axis"]["places"], few["row_axis"]["left_out"], few["left_out"]) == (["Bonn"], 3, 0)
    with pytest.raises(DefinitionError, match="more than 10,000 cells"):
        explore(sales, "chart", node="kept", kind="heatmap", x="day", row="amount", every="hour", bins=200)


def test_a_trend_has_a_number_for_each_period(sales):
    seen = {"kind": "figure", "trend": "seen", "every": "hour", "y": "amount", "measure": "sum"}
    answer, _ = explore(sales, "chart", node="kept", **seen)
    assert (answer["axis"], answer["every"], len(answer["places"])) == ("time", "hour", 6)
    assert {point["x"][11:13]: point["y"] for point in answer["points"]} == {
        "00": 10, "01": 20, "02": 30, "03": 40, "04": 500, "05": 0,
    }  # fmt: skip
    with pytest.raises(DefinitionError, match="A trend needs dates, and shop is of the type String"):
        explore(sales, "chart", node="kept", kind="figure", trend="shop")
    with pytest.raises(DefinitionError, match="Only a key figure has a trend"):
        explore(sales, "chart", node="kept", kind="bar", x="shop", trend="day")


@pytest.mark.parametrize(
    ("values", "number"), [({}, 6), ({"y": "amount", "measure": "max"}, 500), ({"y": "shop", "measure": "distinct"}, 4)]
)
def test_a_key_figure_is_one_number_for_all_rows(sales, values, number):
    answer, _ = explore(sales, "chart", node="kept", kind="figure", **values)
    assert ([point["y"] for point in answer["points"]], answer["rows"]) == ([number], 6)


def test_an_area_has_the_numbers_of_a_line(sales):
    line, _ = explore(sales, "chart", node="kept", kind="line", x="day", color="shop")
    area, _ = explore(sales, "chart", node="kept", kind="area", x="day", color="shop", share=True)
    # The points have no order.
    assert drawn(area) == drawn(line)
    assert {**area, "points": []} == {**line, "points": []}


@pytest.mark.parametrize(
    ("values", "field"),
    [
        ({"kind": "line", "color": "shop", "share": True}, "share"),
        ({"kind": "bar", "share": True}, "share"),
        ({"kind": "bar", "color": "shop", "y": "amount", "measure": "mean", "share": True}, "share"),
        ({"kind": "area", "log": True}, "log"),
        ({"kind": "bar", "color": "shop", "log": True}, "log"),
        ({"kind": "heatmap", "row": "shop", "references": [{"value": 1}]}, "references"),
        ({"kind": "heatmap"}, "row"),
        ({"kind": "bar", "x": ""}, "x"),
        ({"kind": "bar", "color": "shop", "share": True, "references": [{"value": 1}]}, "references"),
        ({"kind": "bar", "y": "amount", "measure": "mean", "color": "shop", "log": True}, None),
        ({"kind": "histogram", "log": True, "references": [{"value": 1, "label": "One"}]}, None),
        ({"kind": "bar", "color": "shop", "share": True}, None),
        ({"kind": "figure", "x": ""}, None),
    ],
)
def test_only_some_settings_of_a_chart_go_together(values, field):
    assert next(iter(Drawing(**{"x": "stars", **values}).problems()), (None,))[0] == field


def test_a_scatter_chart_draws_some_of_many_rows():
    frame = pl.LazyFrame({"a": range(5_000), "b": [float("nan"), *range(4_999)]})
    chart = BaseExploration.parse({"type": "chart", "kind": "scatter", "x": "a", "y": "b"})
    answer = chart.scatter(frame, frame.collect_schema())
    assert (answer.rows, answer.drawn, len(answer.points)) == (4_999, 1_667, 1_667)


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"kind": "bar", "x": "shop", "measure": "mean"}, "Choose the column to take the mean of"),
        ({"kind": "bar", "x": "id", "y": "shop", "measure": "sum"}, "The sum needs numbers, and shop is of the type"),
        ({"kind": "scatter", "x": "shop", "y": "id"}, "A scatter chart needs numbers"),
        ({"kind": "box", "x": "shop"}, "Choose the column whose spread is shown"),
        ({"kind": "bar", "x": "shpo"}, "Did you mean shop"),
    ],
)
def test_a_chart_says_what_it_needs(sales, values, message):
    with pytest.raises(DefinitionError, match=message):
        explore(sales, "chart", node="kept", **values)


def test_a_chart_of_no_rows_is_empty(sales):
    nothing = [{"column": "id", "op": "gt", "value": "99"}]
    kinds = {"bar": "shop", "histogram": "amount", "line": "day", "scatter": "id", "box": "shop", "heatmap": "day"}
    for kind, x in kinds.items():
        answer, _ = explore(sales, "chart", node="kept", kind=kind, x=x, y="amount", row="shop", filters=nothing)
        assert (answer["rows"], answer["points"]) == (0, []), kind


def test_a_chart_can_show_a_query(sales):
    query = "SELECT shop, amount * 2 AS double FROM kept"
    answer, _ = explore(sales, "chart", query=query, kind="bar", x="shop", y="double", measure="max")
    assert drawn(answer)["Köln"] == 1000


# ------------------------------------------------------------------ relations


def test_relations_compare_every_pair_by_its_types():
    from datenstrecke.explorations.types.relations import relations

    data = pl.DataFrame(
        {
            "a": [1.0, 2, 3, 4, 5, 6, 7, 8],
            "b": [-1.0, -2, -3, -4, -5, -6, -7, -8],
            "same": [1.0] * 8,
            "kind": list("xxxxyyyy"),
            "copy": list("ppppqqqq"),
            "mixed": list("pqpqpqpq"),
        }
    )
    groups = {"kind", "copy", "mixed"}
    pairs = [("a", "b"), ("a", "same"), ("a", "kind"), ("kind", "copy"), ("kind", "mixed")]
    found = [(item.measure, item.value) for item in relations(data, pairs, groups)]
    assert found == [
        ("pearson", -1),
        ("pearson", None),
        ("correlation_ratio", 0.8729),
        ("cramers_v", 1),
        ("cramers_v", 0),
    ]


def test_relations_are_ranked_for_a_target(built_example):
    answer, _ = explore(built_example, "relations", node="features", target="churned")
    assert {item["a"] for item in answer["relations"]} == {"churned"}
    assert len(answer["relations"]) == len(answer["columns"]) - 1
    assert max(abs(item["value"]) for item in answer["relations"]) > 0.2
    everything, _ = explore(built_example, "relations", node="features")
    size = len(everything["columns"])
    assert len(everything["relations"]) == size * (size - 1) / 2


def test_relations_leave_out_what_cannot_be_compared(folder):
    names = [f"name {index}" for index in range(60)]
    frame = pl.DataFrame({"name": names, "n": range(60), "tags": [["a"]] * 60})
    frame.write_parquet(folder.root / "data/wide.parquet")
    folder.write("flows/main.yaml", "datasets:\n  wide: {connection: files, path: wide.parquet}\n")
    answer, _ = explore(folder, "relations", node="wide")
    assert (answer["columns"], answer["skipped"], answer["relations"]) == (["n"], ["name", "tags"], [])
    with pytest.raises(DefinitionError, match="name has too many different values"):
        explore(folder, "relations", node="wide", target="name")
