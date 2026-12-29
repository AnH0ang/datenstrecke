import json

import polars as pl
import pytest

from datenstrecke.cli.tests.utils import Done, command_run
from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.formatting import document_format
from datenstrecke.flows.loading import project_load
from datenstrecke.projects.tests.folders import Folder
from datenstrecke.reports.items.chart import ChartItem
from datenstrecke.reports.loading import reports_load
from datenstrecke.reports.reading import report_read

FLOW = """\
datasets:
  orders: {connection: files, path: orders.parquet}
transforms:
  sum_up:
    type: query
    inputs: {data: orders}
    outputs: {data: totals}
    ops: [{group_by: {by: [kind], agg: {amount: SUM(amount)}}}]
  sort_up:
    type: query
    inputs: {data: totals}
    outputs: {data: sorted}
    ops: [{sort: [kind]}]
"""
REPORT = """\
title: Sales
items:
  - type: text
    text: "## All kinds"

  - type: chart
    dataset: totals
    kind: bar
    x: kind
    y: amount
    measure: sum

  - type: table
    query: SELECT id, kind FROM orders WHERE amount > 10
    rows: 2
"""


@pytest.fixture
def sales(folder: Folder) -> Folder:
    folder.write("flows/main.yaml", FLOW)
    folder.write("reports/sales.yaml", REPORT)
    return folder


def problems(folder: Folder, *replaced: tuple[str, str]) -> list[str]:
    text = REPORT
    for old, new in replaced:
        assert old in text
        text = text.replace(old, new)
    folder.write("reports/sales.yaml", text)
    return [item.shown().removeprefix("error  reports/sales.yaml:") for item in folder.check().diagnostics]


# ------------------------------------------------------------------ files


def test_a_report_is_checked_with_its_columns(sales):
    assert problems(sales) == []
    assert problems(sales, ("x: kind", "x: kin")) == ["9: Column kin not found. Did you mean kind?"]
    assert problems(sales, ("y: amount", "y: kind")) == ["10: The sum needs numbers, and kind is of the type String"]
    assert problems(sales, ("SELECT id, kind", "SELECT idd")) == [
        "14: Column idd not found. Did you mean id?",
    ]
    assert problems(sales, ("rows: 2", "filters: [{column: nope, op: not_null}]")) == [
        "14: Column nope not found. Valid columns: id, kind",
    ]


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("dataset: totals", "dataset: total", "7: No dataset total. Did you mean totals?"),
        ("    dataset: totals\n", "", "6: Give either dataset or query"),
        ("rows: 2", "rows: 2\n    dataset: orders", "13: Give either dataset or query"),
        ("kind: bar", "kind: pie", "8: Input should be 'bar', 'line', 'area', "),
        ("type: table", "type: tabel", "13: Unknown type tabel. Did you mean table?"),
        ("kind: bar", "kind: bar\n    share: true", "9: Shares need bars or areas with a color"),
        ("title: Sales", "title: ''", "1: title is empty"),
        ("items:", "itmes:", "2: Unknown field itmes"),
        ("title: Sales", "title: [", "3: expected the node content"),
    ],
)
def test_what_is_wrong_with_a_file_is_told_with_its_line(sales, old, new, message):
    assert problems(sales, (old, new))[0].startswith(message)


def test_only_the_files_of_the_folder_are_reports(sales):
    sales.write("reports/old/sales.yaml", "x: 1")
    sales.write("reports/notes.md", "x")
    sales.write("reports/Weekly Sales.yml", "title: Weekly")
    assert list(reports_load(sales.project())) == ["Weekly Sales", "sales"]
    assert [item.message for item in sales.check().diagnostics] == [
        "Weekly Sales is not a valid name. Use lower-case letters, digits, - and _"
    ]


def test_a_dataset_without_known_columns_has_no_problem_yet(sales):
    sales.write(
        "steps/make.py", "import polars as pl\n\n\ndef make(orders: pl.DataFrame) -> pl.DataFrame:\n    return orders\n"
    )
    code = "  make: {type: python, function: steps.make:make, inputs: {orders: orders}, outputs: {data: made}}\n"
    sales.write("flows/main.yaml", FLOW + code)
    assert problems(sales, ("dataset: totals", "dataset: made"), ("x: kind", "x: nothing")) == []


def test_a_broken_report_stops_no_build(sales):
    sales.write("reports/sales.yaml", "title: [")
    assert set(sales.build().values()) == {"built", "inlined"}


def test_reports_change_no_fingerprint(sales):
    with_report = sales.plan().fingerprints()
    (sales.root / "reports/sales.yaml").unlink()
    assert sales.plan().fingerprints() == with_report


def test_a_report_has_blank_lines_between_its_items():
    apart = "title: Sales\n\nitems:\n  - type: text\n    text: a\n\n  - type: text\n    text: b\n"
    assert document_format(apart.replace("\n\n", "\n")) == apart
    assert document_format(apart) == apart


def test_the_command_line_checks_and_formats_reports(sales):
    def run(*command: str) -> Done:
        return command_run(*command, "-C", str(sales.root))

    assert "in 1 flows, and 1 reports" in run("check").output
    sales.replace("reports/sales.yaml", "\n\n", "\n")
    assert "would change reports/sales.yaml" in run("fmt", "--check").output
    run("fmt")
    assert (sales.root / "reports/sales.yaml").read_text() == document_format(REPORT)
    sales.replace("reports/sales.yaml", "x: kind", "x: kin")
    assert run("check").exit_code == 2


# ------------------------------------------------------------------ numbers


def test_every_item_has_its_numbers_and_their_age(sales):
    sales.build(["totals"])
    text, chart, table = report_read(sales.workspace(), "sales").items
    assert (text.chart, text.table, text.built_at) == (None, None, None)
    assert chart.chart
    # The category without a name is among the values too.
    assert {point.x: point.y for point in chart.chart.points} == {"a": 40, "b": 20, "null": 40}
    assert chart.built_at == sales.workspace().snapshot("totals").created_at
    # A file that is read in place is as old as the moment.
    assert (table.datasets, table.built_at) == (["orders"], None)
    assert table.table
    assert (table.table.rows, table.table.total) == ([[2, "b"], [3, "a"]], 3)


def test_a_table_has_the_totals_of_its_rows(sales):
    extra = "rows: 2\n    shares: [id]\n    totals: [{column: id}]\n    subtotals: kind"
    sales.replace("reports/sales.yaml", "rows: 2", extra)
    table = report_read(sales.workspace(), "sales").items[2].table
    assert table
    # Three rows fit the filter of the query: 2 of b, 3 of a and 4 without a kind.
    assert [(column.name, column.whole) for column in table.columns] == [("id", 9), ("kind", None)]
    assert table.rows == [[2, "b"], [3, "a"]]
    assert [(total.column, total.measure, total.value) for total in table.totals] == [("id", "sum", 9)]
    assert [(item.column, item.after, item.totals[0].value) for item in table.subtotals] == [
        ("kind", 1, 2),
        ("kind", 2, 3),
    ]


def test_a_query_reads_only_the_tables_and_not_what_shares_their_name(sales):
    sales.replace("reports/sales.yaml", "SELECT id, kind FROM orders", "SELECT id AS totals FROM orders")
    assert report_read(sales.workspace(), "sales").items[2].datasets == ["orders"]


def test_what_is_read_through_is_as_old_as_what_it_reads(sales):
    sales.replace("flows/main.yaml", "datasets:\n", "datasets:\n  sorted: {stored: false}\n")
    sales.replace("reports/sales.yaml", "dataset: totals", "dataset: sorted")
    sales.build(["totals"])
    chart = report_read(sales.workspace(), "sales").items[1]
    assert chart.built_at == sales.workspace().snapshot("totals").created_at


def test_an_item_that_fails_does_not_stop_the_others(sales):
    sales.replace("reports/sales.yaml", "FROM orders", "FROM nowhere")
    sales.replace("reports/sales.yaml", "dataset: totals", "dataset: orders")
    chart, table = report_read(sales.workspace(), "sales").items[1:]
    assert (chart.error, table.table) == ("", None)
    assert "nowhere" in table.error


def test_a_missing_or_broken_report_says_so(sales):
    with pytest.raises(DefinitionError, match=r"^No report sale\. Did you mean sales\?$"):
        report_read(sales.workspace(), "sale")
    sales.replace("reports/sales.yaml", "title: Sales\n", "")
    with pytest.raises(DefinitionError, match="Missing field title"):
        report_read(sales.workspace(), "sales")


def test_a_table_can_show_any_value(sales):
    rows = {"list": [[1, 2]], "struct": [{"a": None}], "raw": [b"\xff"], "nan": [float("nan")], "none": [None]}
    pl.DataFrame(rows).write_parquet(sales.root / "data/orders.parquet")
    sales.replace("reports/sales.yaml", "query: SELECT id, kind FROM orders WHERE amount > 10", "dataset: orders")
    shown = json.loads(report_read(sales.workspace(), "sales").items[2].model_dump_json())
    assert shown["table"]["rows"] == [[[1, 2], {"a": None}, "/w==", None, None]]


def test_a_filter_takes_a_number_as_yaml_writes_it(sales):
    sales.replace("reports/sales.yaml", "rows: 2", "filters: [{column: id, op: gt, value: 3}]")
    table = report_read(sales.workspace(), "sales").items[2].table
    assert table
    assert table.rows == [[4, None]]


def test_a_chart_of_a_report_asks_what_the_chart_builder_asks():
    item = ChartItem(dataset="orders", kind="line", x="day", references=[{"value": 3}], title="Orders", width="full")
    assert item.exploration().model_dump(exclude_defaults=True) == {
        "node": "orders",
        "kind": "line",
        "x": "day",
        "references": [{"value": 3}],
    }


def test_files_of_a_project_without_reports_load_as_before():
    assert reports_load(project_load({"datenstrecke.yaml": "version: 2\nproject: shop\n"})) == {}
