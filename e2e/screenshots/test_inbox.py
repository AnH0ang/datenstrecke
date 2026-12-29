from playwright.sync_api import Page

from e2e.screenshots.pictures import shot


def test_inbox(page: Page) -> None:
    page.goto("/inbox")
    shot(page, "inbox", page.get_by_role("button", name="Approve"))
