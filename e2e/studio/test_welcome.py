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
    expect(newcomer).to_have_url(re.compile(r"/projects/demo[-\d]*/overview"))
    slug = newcomer.url.split("/projects/")[1].split("/")[0]
    yield newcomer
    api.post(f"/projects/{slug}/delete", {"confirm": slug})


def guide(page: Page) -> Locator:
    """The part of the guide that shows now."""
    return page.get_by_role("dialog", name=re.compile("."))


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


def test_the_guide_leads_through_the_demo(demo: Page) -> None:
    card = demo.get_by_role("main").get_by_role("list").filter(has_text="Read a flow")
    # There is no data to look into before the first build has ended.
    expect(card.get_by_role("button", name="Look into the data")).to_be_disabled()
    card.get_by_role("button", name="Read a flow").click()
    for title in ("Data flows from card to card", "Click a card to see what it does"):
        expect(guide(demo).get_by_role("heading", name=title)).to_be_visible()
        # The button has the focus, so that the keyboard is enough.
        expect(guide(demo).get_by_role("button", name="Next", exact=True)).to_be_focused()
        demo.keyboard.press("Enter")
    expect(guide(demo).get_by_text("3 of 3")).to_be_visible()
    demo.keyboard.press("Escape")
    expect(demo.get_by_text("3 of 3")).to_have_count(0)

    # What is done stays so, and the guide goes away only when somebody says so.
    demo.reload()
    entry = demo.get_by_role("button", name="Getting started")
    entry.click()
    expect(demo.get_by_text("1 of 8")).to_be_visible()
    demo.get_by_role("button", name="Hide").click()
    expect(entry).to_have_count(0)
    demo.get_by_role("button", name="Help").click()
    demo.get_by_role("menuitem", name="Guide through the demo project").click()
    expect(demo.get_by_role("main").get_by_text("1 of 8")).to_be_visible()


def test_the_parts_about_data_open_after_the_first_build(demo: Page) -> None:
    demo.get_by_role("main").get_by_role("button", name="Look into the data").click(timeout=240_000)
    for title, address in (
        ("Every dataset has a page", "/datasets/features"),
        ("Checks keep bad data out", "/datasets/features"),
        ("Ask your own question in SQL", "/query"),
    ):
        expect(guide(demo).get_by_role("heading", name=title)).to_be_visible()
        expect(demo).to_have_url(re.compile(address))
        guide(demo).get_by_role("button").last.click()
    # The next part follows at once.
    expect(guide(demo).get_by_role("heading", name="Every training is a version")).to_be_visible()
    # Whoever goes somewhere else has seen enough.
    demo.get_by_role("link", name="Runs", exact=True).click()
    expect(demo.get_by_role("heading", name="Runs")).to_be_visible()
    expect(demo.get_by_text("Every training is a version")).to_have_count(0)
