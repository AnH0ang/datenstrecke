import re

from playwright.sync_api import Page, expect

from e2e.locators import choose
from e2e.screenshots.pictures import open_page, resize, shot

QUERY = """\
SELECT f.country, f.plan, COUNT(*) AS customers, AVG(s.probability) AS risk
FROM features f
JOIN churn_scores s ON s.customer_id = f.customer_id
GROUP BY f.country, f.plan
ORDER BY risk DESC"""


def open_tab(page: Page, dataset: str, tab: str) -> None:
    open_page(page, f"/datasets/{dataset}")
    # This state comes from the plan, which arrives after the rest of the page.
    expect(page.get_by_text("Current", exact=True)).to_be_visible()
    page.get_by_role("tab", name=tab).click()


def test_datasets(page: Page) -> None:
    open_page(page, "/datasets")
    shot(page, "datasets", page.get_by_role("cell", name="Current").first)


def test_dataset(page: Page) -> None:
    open_page(page, "/datasets/features")
    shot(page, "dataset-overview", page.get_by_text("Current", exact=True))

    page.get_by_role("button", name="spend", exact=True).click()
    shot(page, "dataset-profile", page.get_by_text("Standard deviation"))
    page.keyboard.press("Escape")

    page.get_by_role("tab", name="Data").click()
    expect(page.get_by_role("gridcell", name="basic").first).to_be_visible()
    page.get_by_role("button", name="Add a filter").click()
    choose(page.get_by_role("combobox").filter(has_text="customer_id"), re.compile("^spend"))
    choose(page.get_by_label("Comparison"), "more than")
    page.get_by_label("Value").fill("500")
    page.get_by_role("button", name="Apply").click()
    shot(page, "dataset-data", page.get_by_text(re.compile("that fit the filter$")))


def test_dataset_charts(page: Page) -> None:
    open_tab(page, "features", "Charts")
    page.get_by_role("radio", name="Bars").click()
    choose(page.get_by_label("Axis", exact=True), re.compile("^country"))
    choose(page.get_by_label("Show", exact=True), "Mean")
    choose(page.get_by_label("Of", exact=True), re.compile("^spend"))
    choose(page.get_by_label("Color", exact=True), re.compile("^plan"))
    shot(page, "dataset-charts", page.get_by_text("Mean of spend for each country, by plan"))


def test_dataset_correlations(page: Page) -> None:
    open_tab(page, "features", "Correlations")
    expect(page.get_by_role("button", name="Chart of plan")).to_be_visible()
    shot(page, "dataset-correlations", page.get_by_role("button", name=re.compile("^plan and spend")))


def test_lineage_of_a_column(page: Page) -> None:
    open_tab(page, "activity", "Lineage")
    choose(page.get_by_label("Column to follow"), re.compile("^spend"))
    # Tall enough for the lists below the graph.
    resize(page, 1020)
    shot(page, "column-lineage", page.get_by_text("Comes from"))


def test_query(page: Page) -> None:
    open_page(page, "/query")
    page.get_by_role("button", name="Columns of features", exact=True).click()
    # The types come with the check.
    expect(page.get_by_text("Boolean", exact=True)).to_be_visible()
    page.locator(".monaco-editor").first.click()
    page.keyboard.insert_text(QUERY)
    page.keyboard.press("ControlOrMeta+Enter")
    # The cursor of the editor blinks until something else is clicked.
    page.get_by_text("15 rows").click()
    shot(page, "query", page.get_by_text("15 rows"))
