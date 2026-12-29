from playwright.sync_api import Page

from e2e.api import PROJECT
from e2e.screenshots.pictures import shot


def test_new_token(page: Page) -> None:
    page.goto("/account")
    page.get_by_role("button", name="New token").click()
    page.get_by_role("dialog").get_by_role("combobox").first.click()
    page.get_by_role("option", name=PROJECT).click()
    page.get_by_label("Name").fill("laptop")
    # The token does not exist yet, so the picture shows no secret.
    shot(page, "token-new", page.get_by_role("checkbox", name="flow:read"))
