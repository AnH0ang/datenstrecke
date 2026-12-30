import re

from playwright.sync_api import Page, expect

from e2e.screenshots.pictures import open_page, shot


def settled(page: Page) -> None:
    """Waits for what the page finds out about the branch one by one."""
    for result in ("Check passed", "2 flow tests passed", "No column goes away"):
        expect(page.get_by_text(result)).to_be_visible(timeout=60_000)


def test_changes(page: Page) -> None:
    open_page(page, "/changes")
    # The editor that shows the diff loads after the page.
    expect(page.locator(".monaco-diff-editor .line-insert").first).to_be_visible()
    settled(page)
    shot(page, "changes", page.get_by_role("button", name="Publish to prod"))


def test_comparison_of_a_dataset_with_prod(page: Page) -> None:
    open_page(page, "/changes")
    page.get_by_role("button", name="features", exact=True).click()
    sheet = page.get_by_role("dialog")
    expect(sheet.get_by_text(re.compile("^1 to 100 of"))).to_be_visible()
    shot(page, "data-comparison", sheet.get_by_role("button", name=re.compile("^Changed")))


def test_review_by_a_second_person(page: Page, playground: str) -> None:
    open_page(page, "/changes", "spend-per-visit", playground)
    expect(page.locator(".monaco-diff-editor .line-insert").first).to_be_visible()
    page.get_by_label("Comment").fill("The first visit counts as one. Looks right.")
    settled(page)
    shot(page, "branch-review", page.get_by_role("button", name="Approve"))
