from playwright.sync_api import Page

from e2e.screenshots.pictures import shot


def test_pools(page: Page) -> None:
    page.goto("/pools")
    shot(page, "pools", page.get_by_text("Online").first)
