import asyncio
import runpy
import uuid

import pytest
from django.conf import settings as django_settings
from django.urls import reverse

from datenstrecke.assistant.selectors import language_model_get, language_model_list, provider_get
from datenstrecke.assistant.services.language_models import (
    language_model_delete,
    language_model_set,
    language_model_test,
)
from datenstrecke.core.exceptions import ApplicationError

QUESTION = {"id": "m1", "role": "user", "parts": [{"type": "text", "text": "Hi"}]}


@pytest.fixture(autouse=True)
def ollama(settings):
    settings.ASSISTANT_PROVIDER = "openai"
    settings.ASSISTANT_OPTIONS = {"base_url": "http://ollama:11434/v1"}
    settings.ASSISTANT_MODELS = ["claude", "meta/Llama-3.3"]


@pytest.fixture
def openrouter(settings):
    """One that a project cannot connect by its name."""
    settings.ASSISTANT_PROVIDER = "openrouter"
    settings.ASSISTANT_OPTIONS = {"api_key": "k"}


def test_every_project_gets_the_models_of_the_installation_after_its_own(shop, gpt, owner, client_of):
    listed = client_of(owner).get(reverse("api:assistant:language-model-list", args=["shop"])).json()["language_models"]
    assert [(item["name"], item["config"]["model"], item["provided"]) for item in listed] == [
        ("gpt", "gpt", False),
        ("claude", "claude", True),
        ("meta-llama-3-3", "meta/Llama-3.3", True),
    ]


@pytest.mark.parametrize(
    ("provider", "options", "address"),
    [
        ("anthropic", {"api_key": "k"}, "https://api.anthropic.com"),
        ("openai", {"api_key": "k"}, "https://api.openai.com/v1"),
        ("openai", {"base_url": "http://ollama:11434/v1"}, "http://ollama:11434/v1"),
        ("openrouter", {"api_key": "k"}, "https://openrouter.ai/api/v1"),
        ("ollama", {"base_url": "http://ollama:11434/v1"}, "http://ollama:11434/v1"),
    ],
)
def test_a_provider_is_known_by_its_name(shop, settings, provider, options, address):
    settings.ASSISTANT_PROVIDER, settings.ASSISTANT_OPTIONS = provider, options
    llama = language_model_get(project=shop, name="meta-llama-3-3")

    async def connected():
        async with provider_get(type=llama.type, config=llama.config, secrets=llama.secrets).connect() as model:
            return model.model_name, str(model.base_url).rstrip("/")

    assert asyncio.run(connected()) == ("meta/Llama-3.3", address)


def test_people_see_which_provider_it_is_but_not_its_options(shop, openrouter, owner, client_of):
    listed = client_of(owner).get(reverse("api:assistant:language-model-list", args=["shop"])).json()["language_models"]
    assert listed[0]["type"] == "named"
    assert listed[0]["config"] == {"model": "claude", "base_url": "", "provider": "openrouter"}
    assert listed[0]["secrets"] == ["options"]


@pytest.mark.parametrize(
    ("provider", "options", "message"),
    [
        ("anthropic", {}, "api_key: "),
        ("openrouter", {}, "OPENROUTER_API_KEY"),
        ("openrouter", {"key": "k"}, "unexpected keyword argument 'key'"),
        ("mistral", {"api_key": "k"}, "install the `mistral` package"),
        ("nonsense", {"api_key": "k"}, "Unknown provider: nonsense"),
    ],
)
def test_the_test_says_what_is_wrong_with_the_settings(shop, settings, provider, options, message):
    settings.ASSISTANT_PROVIDER, settings.ASSISTANT_OPTIONS = provider, options
    with pytest.raises(ApplicationError, match=message):
        language_model_test(language_model=language_model_get(project=shop, name="claude"))


def test_the_limit_of_hosts_is_for_every_provider(shop, openrouter, settings):
    settings.LANGUAGE_MODEL_HOSTS = ["ollama"]
    with pytest.raises(ApplicationError, match=r"does not allow models at openrouter\.ai"):
        language_model_test(language_model=language_model_get(project=shop, name="claude"))


def test_the_assistant_answers_with_a_provided_model(shop, owner, ask, speaks):
    async def talks(messages, info):
        yield "Hello"

    speaks(talks)
    chunks = ask(owner, str(uuid.uuid4()), QUESTION, language_model="meta-llama-3-3")
    assert "Hello" in [chunk.get("delta") for chunk in chunks]


@pytest.mark.parametrize(
    ("given", "options", "models"),
    [
        ({}, {}, []),
        (
            {"PROVIDER": "anthropic", "OPTIONS": "api_key=k"},
            {"api_key": "k"},
            ["claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5"],
        ),
        ({"PROVIDER": "anthropic", "MODELS": "claude-haiku-5-5"}, {}, ["claude-haiku-5-5"]),
        # Only Anthropic has models without a list.
        ({"PROVIDER": "openrouter", "OPTIONS": "api_key=k"}, {"api_key": "k"}, []),
        (
            {"PROVIDER": "openai", "OPTIONS": "api_key=k==,base_url=http://a:1/v1", "MODELS": "qwen3.5:2b, llama"},
            {"api_key": "k==", "base_url": "http://a:1/v1"},
            ["qwen3.5:2b", "llama"],
        ),
    ],
)
def test_the_variables_say_which_models_there_are(monkeypatch, given, options, models):
    for name in ("PROVIDER", "OPTIONS", "MODELS"):
        # Docker Compose passes a variable that nobody set as an empty one.
        monkeypatch.setenv(f"ASSISTANT_{name}", given.get(name, ""))
    read = runpy.run_path(str(django_settings.BASE_DIR / "config/settings/assistant.py"))
    assert (read["ASSISTANT_OPTIONS"], read["ASSISTANT_MODELS"]) == (options, models)


def test_an_installation_without_a_provider_has_no_models(shop, settings):
    settings.ASSISTANT_PROVIDER = ""
    assert language_model_list(project=shop) == []


def test_only_the_installation_says_whether_they_may_see_rows(shop, settings):
    assert not language_model_get(project=shop, name="claude").sees_rows
    settings.ASSISTANT_SEES_ROWS = True
    assert language_model_get(project=shop, name="claude").sees_rows


def test_a_project_can_test_a_provided_model_but_not_delete_it(shop, speaks):
    async def talks(messages, info):
        yield "datenstrecke"

    speaks(talks)
    llama = language_model_get(project=shop, name="meta-llama-3-3")
    assert "does not use tools" in language_model_test(language_model=llama).error
    with pytest.raises(ApplicationError, match="no project can delete it"):
        language_model_delete(language_model=llama)
    assert not shop.language_models.exists()


def test_a_model_of_the_project_hides_a_provided_one_and_never_gets_its_key(shop, settings):
    settings.ASSISTANT_PROVIDER, settings.ASSISTANT_OPTIONS = "anthropic", {"api_key": "k"}
    config = {"model": "claude", "base_url": "https://elsewhere.example.com"}
    with pytest.raises(ApplicationError, match="api_key"):
        language_model_set(project=shop, name="claude", type="anthropic", config=config, secrets={}, sees_rows=False)
    language_model_set(
        project=shop,
        name="claude",
        type="anthropic",
        config=config,
        secrets={"api_key": "own"},
        sees_rows=False,
    )
    assert [item.name for item in language_model_list(project=shop)] == ["claude", "meta-llama-3-3"]
    assert language_model_get(project=shop, name="claude").secrets == {"api_key": "own"}
