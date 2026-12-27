from django.urls import reverse


def test_a_language_model_is_set_listed_tested_and_deleted(shop, owner, client_of, speaks):
    async def calls(messages, info):
        from pydantic_ai.messages import ToolReturnPart
        from pydantic_ai.models.function import DeltaToolCall

        if any(isinstance(part, ToolReturnPart) for part in messages[-1].parts):
            yield "Done"
        else:
            yield {0: DeltaToolCall(name="word_say", json_args='{"word": "datenstrecke"}', tool_call_id="c1")}

    speaks(calls)
    client = client_of(owner)
    body = {"type": "openai", "model": "gpt", "base_url": "http://ollama:11434/v1", "api_key": "secret"}
    made = client.post(reverse("api:assistant:language-model-set", args=["shop", "local"]), body, format="json")
    assert made.json() == {
        "name": "local",
        "type": "openai",
        "config": {"model": "gpt", "base_url": "http://ollama:11434/v1"},
        "secrets": ["api_key"],
        "sees_rows": False,
        "tested_at": None,
        "test_error": "",
    }
    assert client.post(reverse("api:assistant:language-model-test", args=["shop", "local"])).json() == {
        "ok": True,
        "error": "",
    }
    address = reverse("api:assistant:language-model-list", args=["shop"])
    listed = client.get(address).json()["language_models"]
    assert [(item["name"], item["tested_at"] is not None) for item in listed] == [("local", True)]
    client.post(reverse("api:assistant:language-model-delete", args=["shop", "local"]))
    assert client.get(address).json() == {"language_models": []}
