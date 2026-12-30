"""Nobody loses unsaved edits without a question."""

import re
from collections.abc import Callable

import pytest
from playwright.sync_api import Locator, Page, expect

from e2e.api import PROJECT, Api
from e2e.locators import add_after, card


def link(page: Page, name: str) -> Locator:
    return page.locator("[data-slot=sidebar]").get_by_role("link", name=name, exact=True)


def question(page: Page) -> Locator:
    return page.get_by_role("alertdialog", name="Leave the unsaved changes behind?")


def answer(page: Page, button: str) -> None:
    question(page).get_by_role("button", name=button).click()
    expect(question(page)).to_have_count(0)


def switch(page: Page, branch: str) -> None:
    page.get_by_role("button", name=re.compile("^Branch ")).click()
    page.get_by_role("option", name=re.compile(f"^{branch}")).click()


def flow_edit(page: Page, branch: str) -> None:
    page.goto(f"/projects/{PROJECT}?env={branch}&flow=flows/features.yaml")
    add_after(page, "features").click()
    page.keyboard.type("prepare")
    page.keyboard.press("Enter")
    expect(card(page, "prepare_features")).to_be_visible()


def file_edit(page: Page, branch: str) -> None:
    page.goto(f"/projects/{PROJECT}/files?env={branch}&path=README.md")
    page.locator(".monaco-editor").click()
    page.keyboard.insert_text("A draft. ")
    expect(page.get_by_title("Unsaved")).to_be_visible()


def report_edit(page: Page, branch: str) -> None:
    page.goto(f"/projects/{PROJECT}/reports/weekly?env={branch}&edit=true")
    page.get_by_role("textbox", name="Title of the report").fill("Monthly")


@pytest.fixture
def report(api: Api, branch: str) -> None:
    text = "title: Weekly\nitems:\n  - type: text\n    text: Nothing yet\n"
    file = {"path": "reports/weekly.yaml", "content": text, "base_hash": None}
    api.post(f"{api.project}/commits", {"branch": branch, "message": "Add a report", "files": [file]})


def test_the_edits_of_a_flow_survive_other_pages_but_not_another_branch(page: Page, branch: str) -> None:
    flow_edit(page, branch)
    link(page, "Runs").click()
    expect(page.get_by_role("heading", name="Runs")).to_be_visible()
    link(page, "Inbox").click()
    expect(page.get_by_role("heading", name="Inbox")).to_be_visible()
    # From here, the project opens in prod.
    link(page, "Projects").click()
    page.get_by_role("link", name=re.compile(PROJECT)).first.click()
    expect(question(page)).to_contain_text(f"The edits on {branch} are not saved. Switching to main discards them.")
    answer(page, "Cancel")
    page.go_back()
    page.go_back()
    link(page, "Flow").click()
    expect(card(page, "prepare_features")).to_be_visible()

    switch(page, "main")
    answer(page, "Discard and switch")
    switch(page, branch)
    expect(card(page, "features")).to_be_visible()
    expect(card(page, "prepare_features")).to_have_count(0)


def test_leaving_a_file_asks_until_it_is_saved(page: Page, branch: str) -> None:
    page.goto(f"/projects/{PROJECT}/runs?env={branch}")
    link(page, "Files").click()
    page.locator(".monaco-editor").click()
    page.keyboard.insert_text("# A draft\n")
    unsaved = page.get_by_title("Unsaved")
    expect(unsaved).to_be_visible()

    link(page, "Checks").click()
    answer(page, "Cancel")
    page.evaluate("history.back()")
    answer(page, "Cancel")
    expect(unsaved).to_be_visible()

    page.get_by_role("button", name="Save", exact=True).click()
    expect(unsaved).to_have_count(0)
    link(page, "Checks").click()
    expect(page.get_by_role("heading", name="Checks")).to_be_visible()


@pytest.mark.usefixtures("report")
def test_leaving_a_report_asks_until_it_is_saved(page: Page, branch: str) -> None:
    report_edit(page, branch)
    link(page, "Reports").click()
    answer(page, "Cancel")
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_role("button", name="Edit", exact=True)).to_be_visible()
    link(page, "Reports").click()
    expect(page.get_by_role("link", name="Monthly")).to_be_visible()


@pytest.mark.usefixtures("report")
@pytest.mark.parametrize("edit", [flow_edit, file_edit, report_edit])
def test_closing_the_tab_asks(page: Page, branch: str, edit: Callable[[Page, str], None]) -> None:
    edit(page, branch)
    page.once("dialog", lambda dialog: dialog.dismiss())
    with page.expect_event("dialog") as asked:
        page.evaluate("setTimeout(() => location.reload())")
    assert asked.value.type == "beforeunload"
