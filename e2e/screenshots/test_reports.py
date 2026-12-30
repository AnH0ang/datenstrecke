import re

from playwright.sync_api import Page

from e2e.screenshots.pictures import BRANCH, open_page, shot


def test_report(page: Page, bikeshare: str) -> None:
    open_page(page, "/reports/demand", "prod", bikeshare)
    shot(page, "report", page.get_by_text("Trips by the week, in each district"))


def test_edit_a_report(page: Page, bikeshare: str) -> None:
    open_page(page, "/reports/demand", BRANCH, bikeshare)
    page.get_by_role("button", name="Edit", exact=True).click()
    # A chosen tile shows its tools and where a title and a note are written.
    page.get_by_role("button", name=re.compile("^Move Trips by the week")).focus()
    shot(page, "report-edit", page.get_by_role("button", name="Save", exact=True))
