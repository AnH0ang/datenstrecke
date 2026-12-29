import re
from collections.abc import Iterator

import pytest
from playwright.sync_api import Page, expect

from e2e.api import Api
from e2e.screenshots.pictures import resize, shot

ACCOUNT = {"email": "pat@example.com", "password": "also-only-for-e2e"}

pytestmark = pytest.mark.browser_context_args(storage_state=None)


@pytest.fixture
def newcomer(page: Page, api: Api) -> Iterator[Page]:
    """Somebody who has just signed up, and has no project yet."""
    # The account may be there from an earlier run.
    api.post("/account/create", {"name": "Pat Doe", **ACCOUNT}, check=False)
    page.goto("/sign-in")
    page.get_by_label("E-mail").fill(ACCOUNT["email"])
    page.get_by_label("Password").fill(ACCOUNT["password"])
    page.get_by_role("button", name="Sign in", exact=True).click()
    expect(page.get_by_role("heading", name="Welcome, Pat")).to_be_visible()
    yield page
    if found := re.search(r"/projects/(demo[-\d]*)", page.url):
        api.post(f"/projects/{found[1]}/delete", {"confirm": found[1]})


def test_welcome(newcomer: Page) -> None:
    shot(newcomer, "welcome", newcomer.get_by_role("button", name="Open the demo"))


def test_guide(newcomer: Page) -> None:
    resize(newcomer)
    newcomer.get_by_role("button", name="Open the demo").click()
    parts = newcomer.get_by_role("main").get_by_role("list")
    # Everything is built, so that the canvas looks as it does later.
    expect(parts.get_by_role("button", name="Look into the data")).to_be_enabled(timeout=240_000)
    # Without the message that the build has ended.
    newcomer.reload()
    parts.get_by_role("button", name="Read a flow").click()
    expect(newcomer.get_by_text("1 of 3")).to_be_visible()
    shot(newcomer, "guide", newcomer.get_by_role("button", name="Check passed"))
