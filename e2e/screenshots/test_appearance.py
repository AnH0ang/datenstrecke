from playwright.sync_api import Page

from e2e.screenshots.pictures import shot


def test_appearance(page: Page) -> None:
    page.goto("/appearance")
    shot(page, "appearance", page.get_by_role("radio", name="High contrast"))
