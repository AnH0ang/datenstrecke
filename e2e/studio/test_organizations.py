"""An organization of its own, its people, and a notebook that runs apart from the Studio."""

import re
from uuid import uuid4

from playwright.sync_api import Browser, Page, expect

from e2e.api import STACK, Api, person
from e2e.locators import choose


def test_an_operator_creates_an_organization_for_a_customer(page: Page, browser: Browser) -> None:
    key, email = f"acme-{uuid4().hex[:8]}", f"{uuid4().hex}@example.com"
    customer = person("Cleo Customer", email, "correct-horse-battery")
    page.goto("/organizations")
    page.get_by_role("button", name="New organization").click()
    page.get_by_label("Name").fill("Acme GmbH")
    page.get_by_label("Key").fill(key)
    page.get_by_role("button", name="Create", exact=True).click()
    expect(page.get_by_role("heading", name="Acme GmbH")).to_be_visible()

    page.get_by_role("button", name="Limits").click()
    page.get_by_label("Projects", exact=True).fill("1")
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_text("0 of 1", exact=True)).to_be_visible()

    page.get_by_role("button", name="Add member").click()
    sheet = page.get_by_role("dialog")
    sheet.get_by_role("combobox").first.click()
    page.keyboard.type(email)
    page.keyboard.press("Enter")
    choose(sheet.get_by_role("combobox").nth(1), re.compile("^organization-admin"))
    sheet.get_by_role("button", name="Add", exact=True).click()
    expect(page.get_by_role("row", name=re.compile("Cleo Customer"))).to_be_visible()

    # The customer sees the own organization, and none of the projects of others.
    context = browser.new_context(base_url=STACK)
    context.add_cookies([{"name": c.name, "value": c.value or "", "url": STACK} for c in customer.cookies.jar])
    theirs = context.new_page()
    theirs.goto(f"/organizations/{key}")
    expect(theirs.get_by_role("heading", name="Acme GmbH")).to_be_visible()
    expect(theirs.get_by_role("button", name="Limits")).to_have_count(0)
    projects = [item["slug"] for item in Api(customer).get("/projects")["projects"]]
    assert "churn" not in projects


def test_a_notebook_runs_on_a_domain_of_its_own(page: Page, api: Api, branch: str) -> None:
    session = api.post(f"{api.project}/notebooks/sessions", {"path": "notebooks/explore_features.py"}, env=branch)
    page.goto(f"/projects/churn/notebooks/{session['id']}?env={branch}")
    notebook = page.frame_locator("iframe")
    # The kernel answers over a live connection, and reads a dataset of the branch.
    expect(notebook.get_by_role("heading", name="Who churns?")).to_be_visible(timeout=120_000)
    [frame] = [frame for frame in page.frames if "/notebooks/" in frame.url and frame != page.main_frame]
    assert re.fullmatch(r"http://[0-9a-f]{32}\.localhost:\d+", frame.evaluate("location.origin"))
    assert frame.evaluate("document.cookie") == ""
    asked = "url => fetch(url, {credentials: 'include'}).then(() => 'answered', () => 'refused')"
    assert frame.evaluate(asked, f"{STACK}/api/v1/session") == "refused"
    page.get_by_role("button", name="Stop session").click()
    expect(page.get_by_text("The session has stopped")).to_be_visible(timeout=60_000)
