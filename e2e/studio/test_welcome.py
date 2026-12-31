"""What somebody sees who has just signed up: the ways to a first project, the demo, and the guide through it."""

import re
from collections.abc import Iterator
from uuid import uuid4

import pytest
from playwright.sync_api import Browser, Locator, Page, expect

from e2e.api import Api, mail_link


@pytest.fixture
def newcomer(browser: Browser, base_url: str) -> Iterator[Page]:
    with browser.new_context(base_url=base_url) as context:
        page = context.new_page()
        email = f"{uuid4().hex}@example.com"
        page.goto("/sign-in")
        page.get_by_role("link", name="Sign up").click()
        expect(page.get_by_role("heading", name="Sign up")).to_be_visible()
        page.get_by_label("E-mail").fill(email)
        page.get_by_role("button", name="Go on").click()
        expect(page.get_by_text(f"A link is on its way to {email}")).to_be_visible()
        page.goto(mail_link(email, "Confirm your e-mail address"))
        expect(page.get_by_label("E-mail")).to_have_value(email)
        page.get_by_label("Name").fill("Pat Doe")
        page.get_by_label("Password").fill("correct-horse-battery")
        page.get_by_role("button", name="Create account").click()
        expect(page.get_by_role("heading", name="Welcome, Pat")).to_be_visible()
        yield page


@pytest.fixture
def demo(newcomer: Page, api: Api) -> Iterator[Page]:
    newcomer.get_by_role("button", name="Open the demo").click()
    expect(newcomer).to_have_url(re.compile(r"/projects/demo"))
    [slug] = re.findall(r"/projects/(demo[-\d]*)", newcomer.url)
    yield newcomer
    api.post(f"/projects/{slug}/delete", {"confirm": slug})


def guide(page: Page) -> Locator:
    """The step of the guide that shows now, below the page."""
    return page.get_by_role("region", name="Guide")


def test_somebody_who_signs_up_starts_a_project(newcomer: Page, api: Api) -> None:
    slug = f"own-{uuid4().hex[:8]}"
    newcomer.get_by_role("button", name="New project").click()
    dialog = newcomer.get_by_role("dialog")
    expect(dialog.get_by_role("radio", name="Empty")).to_be_checked()
    dialog.get_by_label("Key").fill(slug)
    dialog.get_by_role("button", name="Create project").click()
    expect(newcomer).to_have_url(re.compile(f"/projects/{slug}"))
    newcomer.goto("/")
    expect(newcomer.get_by_role("link", name=slug)).to_be_visible()
    api.post(f"/projects/{slug}/delete", {"confirm": slug})


def test_nobody_waits_for_the_build_to_click_through_the_guide(demo: Page) -> None:
    step, titles = guide(demo), []
    # The button has the focus, so that the keyboard is enough.
    expect(step.get_by_role("button", name="Next", exact=True)).to_be_focused()
    while step.get_by_role("button", name="Next", exact=True).count():
        titles.append(step.get_by_role("heading").inner_text())
        demo.keyboard.press("Enter")
        # The text changes with the click, wherever the page is by then.
        expect(step.get_by_role("heading")).not_to_have_text(titles[-1], timeout=2_000)
    assert titles[0] == "Data flows from card to card"
    assert {"Every dataset has a page", "Every training is a version", "A report is always up to date"} <= {*titles}
    expect(step.get_by_role("heading", name="Hear about it when something breaks")).to_be_visible()
    expect(demo).to_have_url(re.compile("/settings/notifications"))
    step.get_by_role("link", name="Start a project of your own").click()
    expect(demo.get_by_role("dialog").get_by_role("radio", name="Empty")).to_be_checked()


def test_a_page_without_data_has_a_picture_until_it_is_built(demo: Page) -> None:
    step = guide(demo)
    # Any part can come first.
    step.get_by_role("button", name="Read a flow").click()
    demo.get_by_role("button", name="Judge a model").click()
    expect(step.get_by_role("heading", name="Every training is a version")).to_be_visible()
    expect(step.get_by_text("The build is still running")).to_be_visible()
    expect(demo.get_by_text("Not trained yet")).to_be_visible()
    # Nobody has to load the page again.
    expect(step.get_by_text("The build is still running")).to_have_count(0, timeout=240_000)
    expect(demo.get_by_text("roc_auc, validation")).to_be_visible()


def test_the_guide_stays_until_somebody_closes_it(demo: Page) -> None:
    step = guide(demo)
    for _ in range(2):
        step.get_by_role("button", name="Next", exact=True).click()
    expect(step.get_by_text("3 of 3")).to_be_visible()
    # Whoever looks around on their own finds the way back, also after a reload.
    demo.get_by_role("link", name="Runs", exact=True).click()
    expect(demo.get_by_role("heading", name="Runs")).to_be_visible()
    demo.reload()
    expect(step.get_by_text("3 of 3")).to_be_visible()
    step.get_by_role("button", name="Show this step").click()
    expect(demo).to_have_url(re.compile("flow="))
    step.get_by_role("button", name="Close the guide").click()
    expect(step).to_have_count(0)

    # What is done stays so, and the guide goes on with the next part.
    entry = demo.get_by_role("button", name="Getting started")
    entry.click()
    expect(demo.get_by_text("1 of 8")).to_be_visible()
    demo.get_by_role("button", name="Hide").click()
    expect(entry).to_have_count(0)
    demo.get_by_role("button", name="Help").click()
    demo.get_by_role("menuitem", name="Guide through the demo project").click()
    expect(step.get_by_role("heading", name="Every build leaves a run")).to_be_visible()
    # The menu does not take the focus back.
    expect(demo.get_by_role("menu")).to_have_count(0)
    expect(step.get_by_role("button", name="Next", exact=True)).to_be_focused()
    demo.keyboard.press("Escape")
    expect(step).to_have_count(0)
