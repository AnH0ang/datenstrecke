from playwright.sync_api import Page

from e2e.screenshots.pictures import open_page, shot


def test_files(page: Page) -> None:
    open_page(page, "/files")
    page.get_by_role("navigation", name="Files").get_by_role("button", name="features.yaml").first.click()
    shot(page, "files", page.locator(".monaco-editor").get_by_text("customers").first)
