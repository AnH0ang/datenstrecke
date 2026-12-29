from playwright.sync_api import Page

from e2e.screenshots.pictures import shot


def test_roles(page: Page) -> None:
    page.goto("/roles")
    shot(page, "roles", page.get_by_text("Sees everything but rows and secrets"))
