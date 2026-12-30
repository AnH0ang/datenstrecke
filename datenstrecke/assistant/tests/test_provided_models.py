import runpy
import uuid

import pytest
from django.conf import settings as django_settings
from django.urls import reverse

from datenstrecke.assistant.selectors import language_model_get, language_model_list
from datenstrecke.assistant.services.language_models import (
    language_model_delete,
    language_model_set,
    language_model_test,
)
from datenstrecke.core.exceptions import ApplicationError

CLAUDE = {"type": "anthropic", "model": "claude-opus-5-6", "base_url": "", "api_key": "k"}
LLAMA = {"type": "openai", "model": "meta/Llama-3.3", "base_url": "http://ollama:11434/v1", "api_key": ""}

QUESTION = {"id": "m1", "role": "user", "parts": [{"type": "text", "text": "Hi"}]}


@pytest.fixture(autouse=True)
def provided(settings):
    settings.PROVIDED_MODELS = [CLAUDE, LLAMA]


def test_every_project_gets_the_models_of_the_installation_after_its_own(shop, gpt, owner, client_of):
    listed = client_of(owner).get(reverse("api:assistant:language-model-list", args=["shop"])).json()["language_models"]
    assert [(item["name"], item["config"]["model"], item["provided"]) for item in listed] == [
        ("gpt", "gpt", False),
        ("claude-opus-5-6", "claude-opus-5-6", True),
        ("meta-llama-3-3", "meta/Llama-3.3", True),
    ]


def test_the_assistant_answers_with_a_provided_model(shop, owner, ask, speaks):
    async def talks(messages, info):
        yield "Hello"

    speaks(talks)
    chunks = ask(owner, str(uuid.uuid4()), QUESTION, language_model="meta-llama-3-3")
    assert "Hello" in [chunk.get("delta") for chunk in chunks]


@pytest.mark.parametrize(
    ("given", "models"),
    [
        ({}, []),
        # Without a key, the models of Anthropic are of no use.
        ({"ANTHROPIC_MODELS": "claude-opus-5-6"}, []),
        ({"ANTHROPIC_API_KEY": "k"}, ["claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5"]),
        ({"ANTHROPIC_API_KEY": "k", "ANTHROPIC_MODELS": "claude-haiku-5-5"}, ["claude-haiku-5-5"]),
        ({"OPENAI_BASE_URL": "http://ollama:11434/v1", "OPENAI_MODELS": "qwen3.5:2b, llama"}, ["qwen3.5:2b", "llama"]),
    ],
)
def test_the_variables_say_which_models_there_are(monkeypatch, given, models):
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_MODELS", "OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODELS"):
        # Docker Compose passes a variable that nobody set as an empty one.
        monkeypatch.setenv(f"DATENSTRECKE_{name}", given.get(name, ""))
    read = runpy.run_path(str(django_settings.BASE_DIR / "config/settings/assistant.py"))["PROVIDED_MODELS"]
    assert [item["model"] for item in read] == models


def test_only_the_installation_says_whether_they_may_see_rows(shop, settings):
    assert not language_model_get(project=shop, name="claude-opus-5-6").sees_rows
    settings.PROVIDED_MODELS_SEE_ROWS = True
    assert language_model_get(project=shop, name="claude-opus-5-6").sees_rows


def test_a_project_can_test_a_provided_model_but_not_delete_it(shop, speaks):
    async def talks(messages, info):
        yield "datenstrecke"

    speaks(talks)
    llama = language_model_get(project=shop, name="meta-llama-3-3")
    assert "does not use tools" in language_model_test(language_model=llama).error
    with pytest.raises(ApplicationError, match="no project can delete it"):
        language_model_delete(language_model=llama)
    assert not shop.language_models.exists()


def test_a_model_of_the_project_hides_a_provided_one_and_never_gets_its_key(shop):
    config = {"model": "claude", "base_url": "https://elsewhere.example.com"}
    with pytest.raises(ApplicationError, match="api_key"):
        language_model_set(
            project=shop, name="claude-opus-5-6", type="anthropic", config=config, secrets={}, sees_rows=False
        )
    language_model_set(
        project=shop,
        name="claude-opus-5-6",
        type="anthropic",
        config=config,
        secrets={"api_key": "own"},
        sees_rows=False,
    )
    assert [item.name for item in language_model_list(project=shop)] == ["claude-opus-5-6", "meta-llama-3-3"]
    assert language_model_get(project=shop, name="claude-opus-5-6").secrets == {"api_key": "own"}
