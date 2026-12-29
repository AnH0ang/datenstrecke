import re

import pytest
from playwright.sync_api import Page, expect

from e2e.api import PROJECT, Api
from e2e.locators import choose

REPORT = """\
title: Plans
items:
  - type: table
    title: By plan
    query: SELECT plan, COUNT(*) AS customers FROM customers GROUP BY plan ORDER BY plan
    rows: 2
"""


@pytest.fixture
def report(api: Api, branch: str) -> str:
    """The address of a report with two of the three plans."""
    file = {"path": "reports/plans.yaml", "content": REPORT, "base_hash": None}
    api.post(f"{api.project}/commits", {"branch": branch, "message": "Add a report", "files": [file]})
    return f"/projects/{PROJECT}/reports/plans?env={branch}"


def test_a_table_gets_totals_shares_and_colors(page: Page, report: str, branch: str) -> None:
    page.goto(report)
    table = page.get_by_role("table", name="By plan")
    expect(table.get_by_role("row")).to_have_count(3)
    page.get_by_role("button", name="Edit").click()
    page.get_by_role("button", name="Totals and colors").click()

    # Colors show at once.
    page.get_by_role("button", name="Add a color").click()
    choose(page.get_by_label("When color 1 counts"), "At least")
    page.get_by_label("Value of color 1").fill("1")
    choose(page.get_by_label("Color 1", exact=True), "Red")
    number = table.get_by_role("cell").nth(1)
    expect(number).to_have_css("background-color", "rgb(255, 116, 102)")

    # Totals and shares are taken of all rows, which only the server has.
    page.get_by_role("button", name="Add a total").click()
    choose(page.get_by_label("Subtotals for each"), "plan")
    expect(page.get_by_text("its new totals and shares show once the report is saved")).to_be_visible()
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_text(f"Saved to {branch}")).to_be_visible()
    expect(table.get_by_role("row", name="Total", exact=True)).to_contain_text("5,000")
    expect(table.get_by_role("row", name="Total of")).to_have_count(2)
    expect(page.get_by_text("2 of 3 rows · totals count all of them")).to_be_visible()


def test_a_report_fills_the_screen_and_gives_it_back(page: Page, report: str) -> None:
    page.goto(report)
    expect(page.get_by_role("table", name="By plan")).to_be_visible()
    sidebar = page.get_by_role("link", name="Datasets", exact=True)
    expect(sidebar).to_be_visible()
    page.keyboard.press("f")
    expect(page).to_have_url(re.compile("full=true"))
    expect(sidebar).to_be_hidden()
    expect(page.get_by_role("button", name="Edit")).to_be_hidden()
    page.keyboard.press("Escape")
    expect(sidebar).to_be_visible()

    # A screen on the wall opens the address.
    page.goto(f"{report}&full=true")
    expect(page.get_by_role("heading", name="Plans")).to_be_visible()
    expect(sidebar).to_be_hidden()
    page.get_by_role("button", name="Leave full screen").click()
    expect(sidebar).to_be_visible()
