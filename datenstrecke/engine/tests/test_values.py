"""Datasets whose rows are typed into the flow."""

from datetime import date, datetime

import polars as pl

from datenstrecke.engine.explorations import BaseExploration
from datenstrecke.engine.tests.conftest import Folder, flow

TABLE = """\
datasets:
  districts:
    values:
      types: {district: String, area: Float64, opened: Date, open: Boolean, seen: Datetime}
      rows:
        - [north, 4, 2020-04-01, true, 2020-04-01 10:30]
        - ["007", 2.5, null, false, null]

transforms:
  rank:
    type: query
    inputs: {data: districts}
    outputs: {data: ranked}
    ops:
      - sort: [area]
"""


def test_the_rows_get_the_types_of_their_columns(shop: Folder) -> None:
    shop.write("flows/main.yaml", TABLE)
    assert shop.check().diagnostics == []
    assert shop.build() == {"districts": "inlined", "rank": "built"}
    frame = shop.frame("ranked").collect()
    assert frame.schema == {
        "district": pl.String, "area": pl.Float64, "opened": pl.Date, "open": pl.Boolean, "seen": pl.Datetime("us"),
    }  # fmt: skip
    assert frame.rows() == [
        ("007", 2.5, None, False, None),
        ("north", 4.0, date(2020, 4, 1), True, datetime(2020, 4, 1, 10, 30)),
    ]


def test_another_value_rebuilds_what_reads_it(shop: Folder) -> None:
    shop.write("flows/main.yaml", TABLE)
    shop.build()
    assert not shop.plan().work
    shop.replace("flows/main.yaml", "[north, 4,", "[north, 5,")
    assert shop.plan().step("rank").reason == "upstream changed: districts"


def test_a_snapshot_makes_checks_possible(shop: Folder) -> None:
    shop.write("flows/main.yaml", TABLE.replace("    values:", "    checks: [{unique: [district]}]\n    values:", 1))
    assert "Checks need a snapshot" in shop.project().errors[0].message
    shop.replace("flows/main.yaml", "    values:", "    stored: true\n    values:")
    assert shop.build()["districts"] == "built"


def test_a_row_that_does_not_fit_is_named_with_its_line() -> None:
    project = flow(
        "d:\n  values:\n    types: {a: Int64, b: String}\n    rows:\n      - [1, x]\n      - [y, x]\n      - [1]"
    )
    found = [(item.message, item.line, item.field) for item in project.errors]
    assert found == [
        ("Row 2: 'y' in a is no Int64", 7, "values.rows.1"),
        ("Row 3 has the wrong number of values: 1 for 2 columns", 8, "values.rows.2"),
    ]


def test_values_have_no_other_origin() -> None:
    values = "values: {types: {a: Int64}}"
    assert flow(f"d: {{{values}, connection: files, path: x.csv}}").errors[0].message.startswith("Give either")
    writer = "w: {type: sync, inputs: {data: d}, outputs: {data: e}}"
    assert "cannot have values" in flow(f"d: {{{values}}}\ne: {{{values}}}", writer).errors[0].message


def test_a_typed_table_can_be_explored_without_a_build(shop: Folder) -> None:
    shop.write("flows/main.yaml", TABLE)
    profile = BaseExploration.parse({"type": "profile", "node": "districts"}).explore(shop.workspace()).values()
    assert (profile["rows"], len(profile["columns"])) == (2, 5)
    query = "SELECT district FROM districts WHERE open"
    found = BaseExploration.parse({"type": "rows", "query": query}).explore(shop.workspace())
    assert found.rows is not None
    assert found.rows.rows() == [("north",)]
