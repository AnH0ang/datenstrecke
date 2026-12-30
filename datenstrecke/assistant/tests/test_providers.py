import pytest
from pydantic import ValidationError

from datenstrecke.assistant.providers.openai import OpenAICompatible


def test_only_the_model_of_the_development_stack_does_not_think(settings):
    settings.OLLAMA_URL = "http://ollama:11434/v1"
    small = OpenAICompatible(model="qwen", base_url="http://ollama:11434/v1").build(None)
    other = OpenAICompatible(model="gpt", base_url="https://models.example.com/v1").build(None)
    assert small.settings == {"openai_reasoning_effort": "none"}
    assert not other.settings


def test_only_the_address_of_the_own_model_passes_the_list_of_hosts(settings):
    settings.OLLAMA_URL = "http://ollama:11434/v1"
    settings.LANGUAGE_MODEL_HOSTS = ["api.openai.com"]
    OpenAICompatible(model="qwen", base_url="http://ollama:11434/v1")
    for address in ("http://ollama:8000/v1", "https://models.example.com/v1"):
        with pytest.raises(ValidationError, match="does not allow models"):
            OpenAICompatible(model="gpt", base_url=address)
