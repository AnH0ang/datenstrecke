"""The server answers in the language of whoever asks. What it stores and logs stays in English."""

import ast
from gettext import GNUTranslations
from pathlib import Path
from typing import get_args

import pytest
from django.conf import settings
from django.urls import reverse
from django.utils import translation
from rest_framework.test import APIClient

from datenstrecke.api.exception_handlers import translated
from datenstrecke.core.exceptions import NotFoundError
from datenstrecke.flows.schemas import Subject, schema_of
from datenstrecke.flows.selectors import SPOKEN, schema_get
from datenstrecke.projects.repositories import branch_create

GERMAN = settings.LOCALE_PATHS[0] / "de" / "LC_MESSAGES"
SOURCES = Path(settings.BASE_DIR) / "datenstrecke"


def catalog(domain: str) -> GNUTranslations:
    with (GERMAN / f"{domain}.mo").open("rb") as file:
        return GNUTranslations(file)


def said(client: APIClient, **headers: str) -> str:
    answer = client.get(reverse("api:projects:project-get", args=["gone"]), headers=headers)
    return answer.json()["errors"][0]["detail"]


def test_an_error_is_in_the_language_of_the_browser(client_of, owner):
    client = client_of(owner)
    assert said(client) == "Not found."
    assert said(client, accept_language="de-AT,de;q=0.9,en;q=0.5") == "Nicht gefunden."
    assert said(client, accept_language="fr") == "Not found."


def test_the_choice_in_the_studio_counts_before_the_browser(client_of, owner):
    client = client_of(owner)
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"
    assert said(client, accept_language="de") == "Not found."


def test_an_error_is_stored_in_english_whoever_caused_it():
    with translation.override("de"):
        error = NotFoundError("No report {name}", values={"name": "sales"})
        assert (error.message, str(error), translated(error)) == (
            "No report sales",
            "No report sales",
            "Kein Bericht sales",
        )


def test_values_stand_in_a_translated_error(client_of, owner, shop):
    branch_create(shop.slug, "twice", "main")
    address = reverse("api:projects:branch-create", args=[shop.slug])
    answer = client_of(owner).post(address, {"name": "twice"}, format="json", headers={"accept-language": "de"})
    assert answer.json()["errors"][0]["detail"] == "Den Branch twice gibt es schon"


def test_only_preset_roles_are_translated(client_of, owner):
    answer = client_of(owner).get(reverse("api:access:role-list"), headers={"accept-language": "de"}).json()
    abouts = {role["name"]: role["description"] for role in answer["roles"]}
    assert abouts["viewer"] == "Sieht alles außer Zeilen und Geheimnissen"
    scopes = {scope["scope"]: scope["description"] for scope in answer["scopes"]}
    assert scopes["flow:run"] == "Builds starten"


@pytest.mark.parametrize(("language", "text"), [("en", "One flow file."), ("de", "Eine Flow-Datei.")])
def test_the_hints_of_the_forms_are_translated(client, language, text):
    answer = client.get(reverse("api:flows:flow-schema-get"), headers={"accept-language": language})
    assert answer.json()["description"].startswith(text)
    assert {part.strip() for part in answer["Vary"].split(",")} >= {"Cookie", "Accept-Language"}


def test_a_translated_schema_differs_only_in_its_texts():
    def bare(value):
        if isinstance(value, list):
            return [bare(item) for item in value]
        if not isinstance(value, dict):
            return value
        return {name: bare(item) for name, item in value.items() if not (name in SPOKEN and isinstance(item, str))}

    for subject in get_args(Subject.__value__):
        assert bare(schema_get(subject=subject, language="de")) == bare(schema_of(subject))
        assert schema_get(subject=subject, language="en") == schema_of(subject)


def test_every_hint_of_the_engine_has_a_german_text():
    german, missing = catalog("engine"), set()

    def look(value):
        if isinstance(value, list):
            for item in value:
                look(item)
        elif isinstance(value, dict):
            for name, item in value.items():
                if name in SPOKEN and isinstance(item, str) and item and german.gettext(item) == item:
                    missing.add(item)
                look(item)

    for subject in get_args(Subject.__value__):
        look(schema_of(subject))
    # Names, which are the same in both languages.
    assert missing <= NAMES


NAMES = {
    "ARIMA",
    "Azure Blob Storage",
    "CatBoost",
    "Croston",
    "Extra Trees",
    "Google BigQuery.",
    "Google Cloud Storage.",
    "Lasso",
    "LightGBM",
    "Markdown",
    "Snowflake.",
    "Theta",
    "XGBoost",
    "`datenstrecke.yaml`",
}


def test_every_message_of_the_server_has_a_german_text():
    """Also finds a catalog that nobody has compiled after a change."""
    german, missing = catalog("django"), set()
    for path in SOURCES.rglob("*.py"):
        if "tests" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in ("_", "gettext", "gettext_noop")
            ):
                text = node.args[0]
                if isinstance(text, ast.Constant) and german.gettext(text.value) == text.value:
                    missing.add(text.value)
    assert not missing
