from playwright.sync_api import Page

from e2e.api import BIKES
from e2e.screenshots.pictures import BRANCH, open_page, shot


def test_report(page: Page) -> None:
    open_page(page, "/reports/demand", "prod", BIKES)
    shot(page, "report", page.get_by_text("Trips by the week, in each district"))


def test_edit_a_report(page: Page) -> None:
    open_page(page, "/reports/demand", BRANCH, BIKES)
    page.get_by_role("button", name="Edit").click()
    shot(page, "report-edit", page.get_by_role("button", name="Add a text"))
