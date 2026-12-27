from datenstrecke.assistant.providers.openai import OpenAICompatible


def test_only_the_model_of_the_development_stack_does_not_think(settings):
    settings.OLLAMA_URL = "http://ollama:11434/v1"
    small = OpenAICompatible(model="qwen", base_url="http://ollama:11434/v1").build(None)
    other = OpenAICompatible(model="gpt", base_url="https://models.example.com/v1").build(None)
    assert small.settings == {"openai_reasoning_effort": "none"}
    assert not other.settings
