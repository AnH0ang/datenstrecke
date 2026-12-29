from playwright.sync_api import Page, expect

from e2e.screenshots.pictures import open_page, resize, shot

RECENT = "(CAST(ts AS DATE) > ${run.date} - INTERVAL '12 months' AND CAST(ts AS DATE) <= ${run.date})"


def test_query_builder(page: Page) -> None:
    # The transform that writes the dataset features.
    open_page(page, "/edit/join_features")
    page.get_by_role("button", name="Add columns").click()
    page.get_by_role("gridcell", name="customer1@example.com").wait_for()
    # The summaries come after the rows.
    shot(page, "query-builder", page.get_by_text("5 distinct", exact=True))


def test_condition_with_groups(page: Page) -> None:
    open_page(page, "/edit/summarize_activity")
    page.get_by_role("button", name="Filter rows").click()
    page.get_by_role("button", name="Write an expression instead").click()
    condition = f"{RECENT} AND (kind = 'click' OR (kind = 'purchase' AND amount >= 20))"
    page.get_by_role("textbox", name="Condition").fill(condition)
    page.get_by_role("button", name="Edit it in rows instead").click()
    # The form needs most of the window.
    resize(page, 1100)
    border = page.get_by_role("separator").last
    for _ in range(4):
        border.press("ArrowDown")
    border.blur()
    expect(page.get_by_role("gridcell", name="purchase").first).to_be_visible()
    expect(page.get_by_text("2 distinct", exact=True)).to_be_visible()
    shot(page, "condition-groups", page.get_by_text("The time counts back from the date of the run"))
