"""What a table of a report says about all of its rows."""

from datetime import date
from typing import Any

import polars as pl
import pytest

from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.explorations.types.listing import Listing
from datenstrecke.projects.tests.folders import Folder

SALES = pl.DataFrame(
    {
        "shop": ["Ulm", "Bonn", "Ulm", None, "Bonn", None],
        "product": ["a", "a", "b", "b", "c", "c"],
        "sold": [10, 20, 30, None, 40, 0],
        "price": [2.0, 4.0, float("nan"), 6.0, None, 8.0],
        "nothing": pl.Series([None] * 6, dtype=pl.Float64),
        "open": [True, True, False, False, True, False],
        "day": [date(2026, 1, day) for day in range(1, 7)],
    }
)


def read(**values: Any) -> tuple[dict[str, Any], pl.DataFrame]:
    answer, rows = Listing(**values).read(SALES.lazy())
    return answer.model_dump(), rows


def totals(found: list[dict[str, Any]]) -> dict[str, float | None]:
    return {total["column"]: total["value"] for total in found}


def test_a_table_without_settings_is_its_first_rows():
    answer, rows = read(rows=2)
    assert answer == {"total": 6, "wholes": {}, "totals": [], "subtotals": []}
    assert rows.equals(SALES.head(2))


def test_a_share_is_one_of_all_rows_and_not_of_the_ones_that_are_shown():
    answer, rows = read(rows=2, shares=["sold", "nothing"])
    assert answer["wholes"] == {"sold": 100, "nothing": None}
    # The rows keep their numbers, so that whoever shows them can show both.
    assert rows["sold"].to_list() == [10, 20]


def test_totals_count_every_row_and_leave_out_what_is_missing():
    mean = {"column": "price", "measure": "mean"}
    answer, _ = read(rows=1, totals=[{"column": "sold"}, mean, {"column": "nothing"}, {"column": "open"}])
    # Of six prices, one is missing and one is no number. Four are left.
    assert totals(answer["totals"]) == {"sold": 100, "price": 5, "nothing": None, "open": 3}
    assert [total["measure"] for total in answer["totals"]] == ["sum", "mean", "sum", "sum"]


@pytest.mark.parametrize(
    ("measure", "column", "value"),
    [
        ("min", "sold", 0),
        ("max", "sold", 40),
        ("median", "sold", 20),
        ("count", "sold", 6),
        # What is missing is one more value, as in a chart.
        ("distinct", "shop", 3),
        ("count", "shop", 6),
    ],
)
def test_a_total_takes_any_measure(measure, column, value):
    answer, _ = read(totals=[{"column": column, "measure": measure}])
    assert totals(answer["totals"]) == {column: value}


def test_subtotals_bring_the_rows_with_one_value_together():
    answer, rows = read(totals=[{"column": "sold"}, {"column": "price", "measure": "mean"}], subtotals="shop")
    # In the order of their first row, and the rows of one value in the order that they had.
    assert rows.select("shop", "product").rows() == [
        ("Ulm", "a"), ("Ulm", "b"), ("Bonn", "a"), ("Bonn", "c"), (None, "b"), (None, "c"),
    ]  # fmt: skip
    assert rows.columns == SALES.columns
    assert [(item["after"], totals(item["totals"])) for item in answer["subtotals"]] == [
        (2, {"sold": 40, "price": 2}),
        (4, {"sold": 60, "price": 4}),
        (6, {"sold": 0, "price": 7}),
    ]
    # A mean of all rows, and not of the means above it, which would be 4.33.
    assert totals(answer["totals"]) == {"sold": 100, "price": 5}


def test_subtotals_count_the_rows_that_there_is_no_room_for():
    answer, rows = read(rows=3, totals=[{"column": "sold"}], subtotals="shop")
    assert rows["product"].to_list() == ["a", "b", "a"]
    # Bonn has two rows, and the total counts both. The third value is not shown at all.
    assert [(item["after"], totals(item["totals"])) for item in answer["subtotals"]] == [
        (2, {"sold": 40}),
        (3, {"sold": 60}),
    ]
    assert (answer["total"], totals(answer["totals"])) == (6, {"sold": 100})


def test_a_column_can_have_the_name_that_a_number_has_inside():
    frame = SALES.rename({"shop": "rows", "product": "t0", "sold": "value"}).lazy()
    answer, rows = Listing(totals=[{"column": "value"}], subtotals="rows", shares=["value"]).read(frame)
    assert (answer.total, answer.wholes, answer.totals[0].value) == (6, {"value": 100}, 100)
    assert rows.columns[:3] == ["rows", "t0", "value"]


@pytest.mark.parametrize(
    ("values", "field", "message"),
    [
        ({"shares": ["sld"]}, "shares", "Column sld not found. Did you mean sold?"),
        ({"shares": ["shop"]}, "shares", "The sum needs numbers, and shop is of the type String"),
        ({"totals": [{"column": "day"}]}, "totals", "The sum needs numbers, and day is of the type Date"),
        ({"totals": [{"column": "sold"}] * 2}, "totals", "sold has two totals, and there is room for one"),
        ({"subtotals": "shop"}, "subtotals", "Choose in totals which columns have subtotals"),
        ({"totals": [{"column": "sold"}], "subtotals": "shp"}, "subtotals", "Column shp not found. Did you mean shop?"),
        ({"colors": [{"column": "sld"}]}, "colors", "Column sld not found. Did you mean sold?"),
        ({"colors": [{"column": "shop"}]}, "colors", "A color without a rule needs numbers, and shop is of the type "),
        (
            {"colors": [{"column": "sold", "op": "lt", "value": "x"}]},
            "colors",
            "'x' does not fit sold, which is of the type Int64",
        ),
    ],
)
def test_what_does_not_fit_is_told_with_its_field(values, field, message):
    with pytest.raises(DefinitionError) as error:
        read(**values)
    assert (error.value.field, error.value.message[: len(message)]) == (field, message)


def test_a_rule_can_compare_text_and_a_scale_needs_none():
    colors = [{"column": "shop", "op": "eq", "value": "Ulm", "color": "red"}, {"column": "sold", "color": "green"}]
    assert read(colors=colors)[0]["total"] == 6


def test_the_numbers_of_a_table_come_from_the_snapshot(folder: Folder):
    folder.write("flows/main.yaml", "datasets:\n  orders: {connection: files, path: orders.parquet}\n")
    folder.write(
        "reports/sales.yaml",
        "title: Sales\nitems:\n  - type: table\n    dataset: orders\n    rows: 1\n    totals: [{column: amount}]\n",
    )
    assert folder.check().diagnostics == []
    folder.replace("reports/sales.yaml", "column: amount", "column: kind")
    assert [item.shown() for item in folder.check().diagnostics] == [
        "error  reports/sales.yaml:6: The sum needs numbers, and kind is of the type String"
    ]
