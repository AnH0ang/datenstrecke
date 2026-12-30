"""What somebody reads who gets a report by email."""

import re

import polars as pl
import pytest

from datenstrecke.projects.tests.folders import Folder
from datenstrecke.reports.email.letter import Letter, letter_write
from datenstrecke.reports.email.texts import markdown_html
from datenstrecke.reports.loading import reports_load
from datenstrecke.reports.reading import ReportAnswer, report_read

FLOW = "datasets:\n  orders: {connection: files, path: orders.parquet}\n"
LINK = "https://studio.example.com/projects/shop/reports/sales?env=prod"


def written(folder: Folder, items: str, head: str = "title: Sales", warnings: tuple[str, ...] = ()) -> Letter:
    folder.write("flows/main.yaml", FLOW)
    folder.write("reports/sales.yaml", f"{head}\nitems:\n{items}")
    found = reports_load(folder.project())["sales"]
    assert found.report, found.diagnostics
    # As the engine hands it over.
    answer = ReportAnswer.model_validate_json(report_read(folder.workspace(), "sales").model_dump_json())
    return letter_write(report=found.report, answer=answer, project="shop", link=LINK, warnings=[*warnings])


def lines(letter: Letter) -> list[str]:
    return [line for line in letter.text.split("\n") if line]


def cells(html: str) -> list[list[str]]:
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.DOTALL)
    return [
        found for row in rows if (found := re.findall(r'<td align="(?:left|right)"[^>]*>(.*?)</td>', row, re.DOTALL))
    ]


def test_a_letter_has_its_title_its_link_and_the_reason_for_it(folder):
    letter = written(folder, "  - {type: text, text: Hello}\n", 'title: "Sales\\nof today"\ndescription: What we sell')
    # A line break in a subject would let the title add headers of its own.
    assert letter.subject == "shop: Sales of today"
    assert lines(letter) == [
        "Sales of today",
        "What we sell",
        LINK,
        "Hello",
        "The project shop sends this report after a build in prod has renewed its data.",
    ]
    assert f'href="{LINK}"' in letter.html


def test_what_is_too_old_stands_at_the_top(folder):
    letter = written(folder, "  - {type: text, text: Hello}\n", warnings=("orders is too old",))
    assert lines(letter)[1] == "orders is too old"
    assert letter.html.index("orders is too old") < letter.html.index("Hello")


def test_key_figures_stand_together(folder):
    items = """\
  - {type: chart, dataset: orders, kind: figure}
  - {type: chart, dataset: orders, kind: figure, title: Money, y: amount, measure: sum}
  - {type: text, text: Between}
  - {type: chart, dataset: orders, kind: figure, title: Best, y: amount, measure: max}
"""
    letter = written(folder, items)
    assert lines(letter)[2:6] == ["Number of rows: 4", "Money: 100", "Between", "Best: 40"]
    assert letter.html.count('role="presentation"') == 2 + 2


def test_a_key_figure_says_what_it_is_compared_with(folder):
    days = [f"2026-0{month}-10" for month in (1, 1, 2, 3)]
    orders = pl.DataFrame({"day": days, "amount": [10, 10, 40, 50]}).with_columns(pl.col("day").str.to_date())
    orders.write_parquet(folder.root / "data/orders.parquet")
    items = """\
  - type: chart
    title: Money
    note: Without returns
    dataset: orders
    kind: figure
    y: amount
    measure: sum
    trend: day
    every: month
    references: [{value: 200, label: Plan}]
"""
    letter = written(folder, items)
    note = "Without returns · Mar 2026 · +25.0% from Feb 2026 · Plan: 200, 25.0% of it"
    assert lines(letter)[2] == f"Money: 50 ({note})"
    assert note in letter.html


def test_a_table_has_its_totals_and_shares(folder):
    items = """\
  - type: table
    title: Orders
    query: SELECT kind, id, amount FROM orders ORDER BY id
    rows: 3
    shares: [amount]
    totals: [{column: amount}, {column: id, measure: mean}]
    subtotals: kind
"""
    letter = written(folder, items)
    rows = [
        ["a", "1", "10.0%"],
        ["a", "3", "30.0%"],
        ["Total of a", "mean 2", "40.0%"],
        ["b", "2", "20.0%"],
        ["Total of b", "mean 2", "20.0%"],
        ["Total", "mean 2.5", "100.0%"],
    ]
    assert cells(letter.html) == rows
    assert lines(letter)[2:-1] == [
        "ORDERS",
        "kind              id  amount",
        "a                  1   10.0%",
        "a                  3   30.0%",
        "Total of a    mean 2   40.0%",
        "b                  2   20.0%",
        "Total of b    mean 2   20.0%",
        "Total       mean 2.5  100.0%",
        "3 of 4 rows · totals and shares count all of them",
    ]


def test_a_long_table_is_cut_and_says_so(folder):
    pl.DataFrame({"id": range(80), "kind": ["a"] * 60 + ["b"] * 20}).write_parquet(folder.root / "data/orders.parquet")
    items = "  - {type: table, dataset: orders, rows: 80, totals: [{column: id}], subtotals: kind}\n"
    letter = written(folder, items)
    found = cells(letter.html)
    # Fifty rows of the first kind, its subtotal, and the total. The second kind has no row, so it has no subtotal.
    assert [len(found), found[-2], found[-1]] == [52, ["1,770", "Total of a"], ["3,160", "Total"]]
    assert "50 of 80 rows · totals count all of them" in letter.html


@pytest.mark.parametrize(
    ("chart", "title", "rows"),
    [
        (
            "kind: bar, x: kind, y: amount, measure: sum",
            "Sum of amount for each kind",
            [["a", "40"], ["null", "40"], ["b", "20"]],
        ),
        (
            "kind: bar, x: kind, color: id, share: true",
            "Share of the number of rows for each kind, by id",
            [
                ["a", "50.0%", "0.0%", "50.0%", "0.0%"],
                ["b", "0.0%", "100.0%", "0.0%", "0.0%"],
                ["null", "0.0%", "0.0%", "0.0%", "100.0%"],
            ],
        ),
        (
            "kind: histogram, x: amount, bins: 2",
            "Distribution of amount",
            [["0 to 20", "1"], ["20 to 40", "3"]],
        ),
        ("kind: box, x: kind, y: amount", "Spread of amount for each kind", None),
        ("kind: heatmap, x: id, row: kind, bins: 4", "Number of rows for each id and kind", None),
        ("kind: scatter, x: id, y: amount", "amount against id", []),
        ("kind: line, x: id, y: amount, measure: mean", "Mean of amount for each id", None),
    ],
)
def test_a_chart_is_a_small_table(folder, chart, title, rows):
    letter = written(folder, f"  - {{type: chart, dataset: orders, {chart}}}\n")
    assert title in letter.html
    found = cells(letter.html)
    if rows is None:
        assert found
    else:
        assert found == rows


def test_a_long_axis_shows_its_newest_times(folder):
    days = pl.date_range(pl.date(2026, 1, 1), pl.date(2026, 1, 20), eager=True)
    pl.DataFrame({"day": days, "id": range(20)}).write_parquet(folder.root / "data/orders.parquet")
    chart = "dataset: orders, kind: line, x: day, y: id, measure: max, every: day, references: [{value: 9}]"
    letter = written(folder, f"  - {{type: chart, {chart}}}\n")
    found = cells(letter.html)
    assert [len(found), found[0], found[-1]] == [12, ["9 Jan 2026", "8"], ["20 Jan 2026", "19"]]
    assert "The last 12 of 20 · Line: 9" in letter.html


def test_an_item_without_numbers_says_why(folder):
    letter = written(folder, "  - {type: table, query: SELECT id FROM nowhere}\n  - {type: text, text: After}\n")
    assert "No numbers: " in letter.html
    assert "After" in letter.html


def test_nothing_out_of_the_data_is_read_as_html(folder):
    evil = "<script>alert(1)</script>"
    pl.DataFrame({"id": [1], "kind": [evil], evil: [1]}).write_parquet(folder.root / "data/orders.parquet")
    items = f"""\
  - {{type: table, title: "{evil}", dataset: orders, totals: [{{column: id}}], subtotals: kind}}
  - {{type: chart, dataset: orders, kind: bar, x: kind}}
  - {{type: text, title: "{evil}", text: "{evil} and [a link](javascript:alert(1))"}}
"""
    letter = written(folder, items, f'title: "{evil}"\ndescription: "{evil}"', warnings=(evil,))
    assert "<script" not in letter.html
    assert "javascript:" not in letter.html
    assert letter.html.count("&lt;script&gt;") >= 9


def test_markdown_keeps_only_links_that_lead_outside():
    text = "## Week\n\nSee [orders](orders), [the wiki](https://example.com) and **this**.\n\n| a |\n| - |\n| 1 |"
    html = markdown_html(text)
    assert re.search(r"<h2 style=[^>]+>Week</h2>", html)
    assert 'See orders, <a href="https://example.com">the wiki</a> and <strong>this</strong>.' in html
    assert "<td>1</td>" in html


def test_markdown_shows_no_pictures_and_no_html():
    # The address of a picture would tell another server who reads the email.
    html = markdown_html(
        '![A cat](https://example.com/cat.png) <img src="x" onerror="y">\n\n<!-- note -->\n\n<b>bold</b>'
    )
    assert html == "<p>A cat </p>\n<p>bold</p>\n"
