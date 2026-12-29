import pytest
from playwright.sync_api import Page

from e2e.screenshots.pictures import shot


@pytest.mark.browser_context_args(storage_state=None)
def test_sign_in(page: Page) -> None:
    page.goto("/sign-in")
    shot(page, "sign-in", page.get_by_role("button", name="Sign in", exact=True))
