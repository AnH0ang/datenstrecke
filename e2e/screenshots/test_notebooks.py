from playwright.sync_api import Page, expect

from e2e.screenshots.pictures import open_page, shot


def test_notebook(page: Page) -> None:
    open_page(page, "/notebooks")
    # A run that was stopped leaves a session, which has a button like this above the one of the notebook.
    page.get_by_role("button", name="Open", exact=True).last.click()
    shot(page, "notebook", page.frame_locator("iframe").get_by_role("heading", name="Who churns?"))
    page.get_by_role("button", name="Stop session").click()
    # Until then, the next run would open this session again.
    expect(page.get_by_text("The session has stopped")).to_be_visible()
