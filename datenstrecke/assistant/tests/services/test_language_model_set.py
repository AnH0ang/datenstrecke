import pytest

from datenstrecke.assistant.services.language_models import language_model_set
from datenstrecke.core.exceptions import ApplicationError

HOME = {"model": "gpt", "base_url": "https://models.example.com/v1"}


def put(project, type="openai", config=HOME, **secrets):
    return language_model_set(project=project, name="gpt", type=type, config=config, secrets=secrets, sees_rows=False)


def test_a_key_stays_until_the_address_changes(shop):
    assert put(shop, api_key="k").secrets == {"api_key": "k"}
    assert put(shop, config={**HOME, "model": "gpt-2"}).secrets == {"api_key": "k"}
    # Otherwise whoever may change the address could have the key sent to a server of their own.
    assert put(shop, config={**HOME, "base_url": "https://elsewhere.example.com"}).secrets == {}


@pytest.mark.parametrize(
    ("type", "config", "message"),
    [
        ("openai", {"model": "gpt", "base_url": ""}, "base_url: "),
        ("openai", {"model": "gpt", "base_url": "models.example.com"}, "starts with https://"),
        ("anthropic", {"model": "claude", "base_url": ""}, "api_key: "),
        ("llama", HOME, "Unknown type llama"),
    ],
)
def test_what_is_wrong_is_named(shop, type, config, message):
    with pytest.raises(ApplicationError, match=message):
        put(shop, type=type, config=config)


def test_an_installation_can_limit_the_hosts(shop, settings):
    settings.LANGUAGE_MODEL_HOSTS = ["ollama"]
    with pytest.raises(ApplicationError, match=r"does not allow models at models\.example\.com"):
        put(shop)
    put(shop, config={"model": "gpt", "base_url": "http://ollama:11434/v1"})
