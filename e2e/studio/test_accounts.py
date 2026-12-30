"""How people come in who have no account yet, or who have forgotten the password. The links come by mail."""

import hmac
import re
import time
from base64 import b32decode
from uuid import uuid4

import pytest
from playwright.sync_api import Browser, Page, expect

from e2e.api import Api, mail_link, mail_text, person
from e2e.locators import choose

PASSWORD = "correct-horse-battery"


@pytest.fixture
def stranger(browser: Browser, base_url: str) -> Page:
    """Somebody who is not signed in."""
    return browser.new_context(base_url=base_url).new_page()


def sign_in(page: Page, email: str, password: str) -> None:
    page.goto("/sign-in")
    page.get_by_label("E-mail").fill(email)
    page.get_by_label("Password").fill(password)
    page.get_by_role("button", name="Sign in", exact=True).click()


def join(page: Page, link: str) -> None:
    page.goto(link)
    page.get_by_label("Name").fill("Nina New")
    page.get_by_label("Password").fill(PASSWORD)
    page.get_by_role("button", name="Create account").click()
    expect(page.get_by_role("heading", name="Welcome, Nina")).to_be_visible()


def test_somebody_makes_an_account_with_an_invitation(page: Page, stranger: Page) -> None:
    email = f"{uuid4().hex}@example.com"
    page.goto("/access")
    page.get_by_role("button", name="Add access").click()
    sheet = page.get_by_role("dialog")
    sheet.get_by_role("combobox").first.click()
    page.keyboard.type(email)
    page.keyboard.press("Enter")
    choose(sheet.get_by_role("combobox").nth(1), re.compile("^project-creator"))
    sheet.get_by_role("button", name="Add", exact=True).click()
    link = mail_link(email, "You have a role")
    join(stranger, link)

    # It worked once. The person has an account now, and no invitation is left.
    page.goto(link)
    expect(page.get_by_text("This link does not work any more")).to_be_visible()
    page.goto("/access")
    page.get_by_role("row", name=email).get_by_role("button").click()
    expect(page.get_by_role("menuitem", name="Remove")).to_be_visible()
    expect(page.get_by_role("menuitem", name="Invite again")).to_have_count(0)

    stranger.goto("/account")
    stranger.get_by_role("button", name="Change password").click()
    stranger.get_by_label("Current password").fill(PASSWORD)
    stranger.get_by_label("New password").fill("staple-of-the-horse")
    stranger.get_by_role("dialog").get_by_role("button", name="Change password").click()
    expect(stranger.get_by_text("Your password is changed")).to_be_visible()


def test_a_second_factor_asks_for_a_code(page: Page, stranger: Page, api: Api) -> None:
    email = f"{uuid4().hex}@example.com"
    [role] = [role["id"] for role in api.get("/instance/members")["roles"] if role["name"] == "project-creator"]
    api.post("/instance/members/create", {"kind": "person", "principal": email, "role": role})
    join(stranger, mail_link(email, "You have a role"))

    stranger.goto("/account")
    stranger.get_by_role("button", name="Set up").click()
    key = stranger.get_by_role("textbox", name="Or enter this key").input_value()
    stranger.get_by_label("Code of the app").fill(code_of(key))
    stranger.get_by_label("Your password").fill(PASSWORD)
    stranger.get_by_role("button", name="Turn on").click()
    recovery = stranger.get_by_role("dialog").get_by_role("listitem").first.inner_text()
    stranger.get_by_role("button", name="I have saved them").click()
    expect(stranger.get_by_text("10 of 10 recovery codes are left")).to_be_visible()

    stranger.context.clear_cookies()
    sign_in(stranger, email, PASSWORD)
    code = stranger.get_by_role("textbox", name="Code")
    code.fill("not a code")
    stranger.get_by_role("button", name="Sign in", exact=True).click()
    expect(stranger.get_by_text("This code is wrong")).to_be_visible()
    code.fill(recovery)
    stranger.get_by_role("button", name="Sign in", exact=True).click()
    expect(stranger.get_by_role("heading", name="Welcome, Nina")).to_be_visible()

    page.goto("/access")
    page.get_by_role("row", name=email).get_by_role("button", name="Take away").click()
    page.get_by_role("alertdialog").get_by_role("button", name="Take away").click()
    expect(page.get_by_text("The second factor is gone")).to_be_visible()
    stranger.context.clear_cookies()
    sign_in(stranger, email, PASSWORD)
    expect(stranger.get_by_role("heading", name="Welcome, Nina")).to_be_visible()


def code_of(key: str) -> str:
    """What an authenticator app shows now."""
    digest = hmac.digest(b32decode(key), (int(time.time()) // 30).to_bytes(8), "sha1")
    start = digest[-1] & 15
    return f"{(int.from_bytes(digest[start : start + 4]) & 0x7FFF_FFFF) % 1_000_000:06}"


def test_somebody_who_forgot_the_password_gets_a_new_one(stranger: Page) -> None:
    email = f"{uuid4().hex}@example.com"
    person("Nina New", email, "forgotten-horse-battery")
    stranger.goto("/sign-in")
    stranger.get_by_role("link", name="Forgot your password?").click()
    expect(stranger.get_by_role("heading", name="Forgot your password?")).to_be_visible()
    stranger.get_by_label("E-mail").fill(email)
    stranger.get_by_role("button", name="Send the link").click()
    expect(stranger.get_by_role("heading", name="Check your inbox")).to_be_visible()

    stranger.goto(mail_link(email, "Choose a new password"))
    stranger.get_by_label("New password").fill(PASSWORD)
    stranger.get_by_role("button", name="Change password").click()
    expect(stranger.get_by_text("Your password is changed")).to_be_visible()
    sign_in(stranger, email, PASSWORD)
    expect(stranger.get_by_role("heading", name="Welcome, Nina")).to_be_visible()


def test_who_signs_up_again_hears_about_the_account(stranger: Page) -> None:
    """The page says the same as to everybody else, so that nobody can ask it who has an account."""
    email = f"{uuid4().hex}@example.com"
    person("Nina New", email, PASSWORD)
    stranger.goto("/sign-up")
    stranger.get_by_label("E-mail").fill(email)
    stranger.get_by_role("button", name="Go on").click()
    expect(stranger.get_by_text(f"A link is on its way to {email}")).to_be_visible()
    assert "/sign-in" in mail_text(email, "You have an account")
