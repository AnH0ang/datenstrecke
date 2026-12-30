from playwright.sync_api import Page

from e2e.screenshots.pictures import open_page, shot


def test_checks(page: Page) -> None:
    open_page(page, "/checks")
    shot(page, "checks", page.get_by_role("link", name="evaluation"))
