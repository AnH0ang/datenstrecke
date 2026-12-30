from uuid import uuid4

import pytest
from playwright.sync_api import Browser, Dialog, Page, StorageState, expect

from e2e.api import EMAIL, PROJECT, mail_text
from e2e.locators import card


def test_a_chosen_language_counts_for_the_studio_and_the_server(page: Page) -> None:
    page.goto("/appearance")
    page.get_by_role("combobox", name="Interface language").click()
    page.get_by_role("option", name="Deutsch").click()

    expect(page.get_by_role("heading", name="Darstellung")).to_be_visible()
    expect(page.locator("html")).to_have_attribute("lang", "de")
    # The server answers this one.
    page.goto("/projects/gone/overview")
    expect(page.get_by_text("Nicht gefunden.").first).to_be_visible()

    page.goto("/appearance")
    page.get_by_role("combobox", name="Sprache der Oberfläche").click()
    page.get_by_role("option", name="Wie im Browser").click()
    expect(page.get_by_role("heading", name="Appearance")).to_be_visible()


@pytest.mark.parametrize(
    ("locale", "title"), [("de-AT", "Datensätze"), ("es-MX", "Conjuntos de datos"), ("vi-VN", "Tập dữ liệu")]
)
def test_the_studio_starts_in_the_language_of_the_browser(
    browser: Browser, base_url: str, signed_in: StorageState, churn: str, locale: str, title: str
) -> None:
    with browser.new_context(base_url=base_url, storage_state=signed_in, locale=locale) as context:
        page = context.new_page()
        page.goto(f"/projects/{churn}/datasets")
        expect(page.get_by_role("heading", name=title)).to_be_visible()


def test_another_language_asks_before_unsaved_edits_are_lost(page: Page, branch: str) -> None:
    page.goto(f"/projects/{PROJECT}?env={branch}&flow=flows/features.yaml")
    card(page, "features").click()
    page.keyboard.press("d")
    expect(page.get_by_title("Unsaved changes")).to_be_visible()

    # Through the command bar, because a new page would lose the edits as well.
    page.keyboard.press("ControlOrMeta+k")
    page.get_by_role("combobox").fill("Appearance")
    page.get_by_role("option", name="Appearance").click()
    asked: list[str] = []

    def stay(dialog: Dialog) -> None:
        asked.append(dialog.type)
        dialog.dismiss()

    page.on("dialog", stay)
    page.get_by_role("combobox", name="Interface language").click()
    page.get_by_role("option", name="Deutsch").click()
    expect(page.get_by_role("heading", name="Appearance")).to_be_visible()
    assert asked == ["beforeunload"]


@pytest.mark.parametrize(
    ("path", "email", "button", "subject", "text"),
    [
        ("/sign-up", "", "Weiter", "Bestätigen Sie Ihre E-Mail-Adresse", "Ohne den Link entsteht kein Konto."),
        ("/forgot-password", EMAIL, "Link senden", "Wählen Sie ein neues Passwort", "Ihr Passwort bleibt, wie es ist."),
    ],
)
def test_a_link_comes_in_the_language_of_whoever_asks(
    browser: Browser, base_url: str, path: str, email: str, button: str, subject: str, text: str
) -> None:
    email = email or f"{uuid4().hex}@example.com"
    with browser.new_context(base_url=base_url, locale="de-DE") as context:
        page = context.new_page()
        page.goto(path)
        page.get_by_label("E-Mail").fill(email)
        page.get_by_role("button", name=button).click()
        assert text in mail_text(email, subject)
