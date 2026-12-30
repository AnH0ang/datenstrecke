import json

import polars as pl
import pytest

from datenstrecke.cli.tests.utils import Done, command_run
from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.formatting import document_format
from datenstrecke.explorations.types.choice import Choice
from datenstrecke.flows.loading import project_load
from datenstrecke.projects.tests.folders import Folder
from datenstrecke.reports.items.chart import ChartItem
from datenstrecke.reports.loading import reports_load
from datenstrecke.reports.reading import draft_read, report_read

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
        ("rows: 2", "place: {x: 8, y: 0, width: 6, height: 4}", "15: It ends in column 14, and the page has 12"),
        ("rows: 2", "place: {x: 0, y: 0, width: 6}", "15: Missing field height"),
        ("items:", "filters: [{column: knd}]\nitems:", "2: No item has a column knd. Did you mean kind?"),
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


# ------------------------------------------------------------------ filters

FILTERED = """\
title: Sales
filters:
  - {column: kind, label: Kind of thing}
  - {column: day}
  - {column: amount}
items:
  - {type: table, title: All, query: "SELECT id, kind, amount, day FROM days ORDER BY id"}
  - {type: chart, title: Large, dataset: days, kind: figure, filters: [{column: amount, op: gt, value: 15}]}
  - {type: table, title: Counted, query: "SELECT COUNT(*) AS n FROM days"}
"""


@pytest.fixture
def filtered(folder: Folder) -> Folder:
    days = pl.Series(["2026-01-01T09:00", "2026-01-02T00:00", "2026-01-02T23:30", None]).str.to_datetime()
    rows = {"id": [1, 2, 3, 4], "kind": ["a", "b", "a", None], "amount": [10, 20, 30, 40], "day": days}
    pl.DataFrame(rows).write_parquet(folder.root / "data/days.parquet")
    folder.write("flows/main.yaml", "datasets:\n  days: {connection: files, path: days.parquet}\n")
    folder.write("reports/sales.yaml", FILTERED)
    assert folder.check().diagnostics == []
    return folder


def ids(folder: Folder, **choice: object) -> list[int]:
    table = report_read(folder.workspace(), "sales", [Choice.model_validate(choice)]).items[0].table
    assert table
    return [row[0] for row in table.rows]


def test_a_filter_offers_the_values_of_its_column(filtered):
    kind, day, amount = report_read(filtered.workspace(), "sales").filters
    assert (kind.label, kind.kind, kind.values, kind.more) == ("Kind of thing", "choice", ["a", "b", "null"], False)
    assert (day.label, day.kind, day.low, day.high) == ("day", "time", "2026-01-01", "2026-01-02")
    assert (amount.kind, amount.low, amount.high) == ("number", "10.0", "40.0")


def test_a_filter_offers_only_what_the_items_show(filtered):
    filtered.replace("reports/sales.yaml", "SELECT id, kind, amount, day FROM days", "SELECT id FROM days")
    # Only the item with the large amounts is left, and it does not show the smallest one.
    assert report_read(filtered.workspace(), "sales").filters[2].low == "20.0"


def test_a_choice_narrows_down_every_item_that_has_the_column(filtered):
    choices = [Choice(column="kind", values=["a"])]
    everything, large, counted = report_read(filtered.workspace(), "sales", choices).items
    assert everything.table
    assert [row[0] for row in everything.table.rows] == [1, 3]
    assert large.chart
    assert large.chart.points[0].y == 1
    # Its rows are counted before anybody can filter them, and it says so.
    assert counted.table
    assert (counted.table.rows, counted.unfiltered) == ([[4]], ["kind"])
    assert (everything.unfiltered, large.unfiltered) == ([], [])


@pytest.mark.parametrize(
    ("choice", "found"),
    [
        ({"column": "kind", "values": ["b", "null"]}, [2, 4]),
        ({"column": "amount", "low": "20", "high": "30"}, [2, 3]),
        # The last day counts as a whole.
        ({"column": "day", "low": "2026-01-02", "high": "2026-01-02"}, [2, 3]),
        ({"column": "day", "high": "2026-01-01"}, [1]),
        ({"column": "kind"}, [1, 2, 3, 4]),
    ],
)
def test_a_choice_keeps_values_or_what_lies_between_two(filtered, choice, found):
    assert ids(filtered, **choice) == found


def test_nobody_filters_by_what_the_report_does_not_offer(filtered):
    with pytest.raises(DefinitionError, match="This report has no filter for id"):
        ids(filtered, column="id", values=["1"])


def test_a_choice_that_fits_no_value_is_told_at_the_item(filtered):
    items = report_read(filtered.workspace(), "sales", [Choice(column="day", low="soon")]).items
    assert items[0].error == "'soon' is no date, and day needs one"


def test_items_have_numbers_before_they_are_saved(filtered):
    items = [
        {"type": "chart", "dataset": "days", "kind": "figure", "place": {"x": 0, "y": 0, "width": 3, "height": 3}},
        {"type": "chart", "dataset": "days", "kind": "bar"},
        {"type": "table", "rows": 2},
        {"type": "text", "text": "Hello"},
    ]
    figure, unfinished, empty, text = draft_read(filtered.workspace(), items).items
    assert figure.chart
    assert figure.chart.points[0].y == 4
    assert unfinished.error == "Choose the column on the axis"
    assert empty.error == "Give either dataset or query"
    assert (text.chart, text.table, text.error) == (None, None, "")
