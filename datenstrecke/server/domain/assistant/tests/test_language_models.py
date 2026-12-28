import pytest

from datenstrecke.server.domain.assistant.schemas import LanguageModelInput
from datenstrecke.server.domain.assistant.services.language_models import LanguageModelService
from datenstrecke.server.lib.exceptions import ApplicationError
from datenstrecke.server.tests.client import got, posted

MODELS = "/projects/shop/language-models"
HOME = {"model": "gpt", "base_url": "https://models.example.com/v1"}


async def test_a_language_model_is_set_listed_tested_and_deleted(shop, owner, client_of, speaks):
    async def calls(messages, info):
        from pydantic_ai.messages import ToolReturnPart
        from pydantic_ai.models.function import DeltaToolCall

        if any(isinstance(part, ToolReturnPart) for part in messages[-1].parts):
            yield "Done"
        else:
            yield {0: DeltaToolCall(name="word_say", json_args='{"word": "datenstrecke"}', tool_call_id="c1")}

    speaks(calls)
    client = await client_of(owner)
    body = {"type": "openai", "model": "gpt", "base_url": "http://ollama:11434/v1", "api_key": "secret"}
    assert await posted(client, f"{MODELS}/local", **body) == {
        "name": "local",
        "type": "openai",
        "config": {"model": "gpt", "base_url": "http://ollama:11434/v1"},
        "secrets": ["api_key"],
        "sees_rows": False,
        "tested_at": None,
        "test_error": "",
    }
    assert await posted(client, f"{MODELS}/local/test") == {"ok": True, "error": ""}
    listed = (await got(client, MODELS))["language_models"]
    assert [(item["name"], item["tested_at"] is not None) for item in listed] == [("local", True)]
    assert await posted(client, f"{MODELS}/local/delete") == {"deleted": True}
    assert await got(client, MODELS) == {"language_models": []}


@pytest.fixture
def put(shop, db_session):
    async def call(type="openai", config=HOME, **secrets):
        data = LanguageModelInput(type=type, **config, **secrets)
        return await LanguageModelService(db_session).define(shop, "gpt", data)

    return call


async def test_a_key_stays_until_the_address_changes(put):
    assert (await put(api_key="k")).secrets == {"api_key": "k"}
    assert (await put(config={**HOME, "model": "gpt-2"})).secrets == {"api_key": "k"}
    # Otherwise whoever may change the address could have the key sent to a server of their own.
    assert (await put(config={**HOME, "base_url": "https://elsewhere.example.com"})).secrets == {}


@pytest.mark.parametrize(
    ("type", "config", "message"),
    [
        ("openai", {"model": "gpt", "base_url": ""}, "base_url: "),
        ("openai", {"model": "gpt", "base_url": "models.example.com"}, "starts with https://"),
        ("anthropic", {"model": "claude", "base_url": ""}, "api_key: "),
        ("llama", HOME, "Unknown type llama"),
    ],
)
async def test_what_is_wrong_is_named(put, type, config, message):
    with pytest.raises(ApplicationError, match=message):
        await put(type=type, config=config)


async def test_an_installation_can_limit_the_hosts(put, settings):
    settings.server.language_model_hosts = ["ollama"]
    with pytest.raises(ApplicationError, match=r"does not allow models at models\.example\.com"):
        await put()
    await put(config={"model": "gpt", "base_url": "http://ollama:11434/v1"})


async def test_a_model_without_tools_does_not_suit_the_assistant(gpt, speaks, db_session):
    async def talks(messages, info):
        yield "datenstrecke"

    speaks(talks)
    assert "does not use tools" in (await LanguageModelService(db_session).test(gpt)).error
    assert gpt.tested_at
    assert "does not use tools" in gpt.test_error
