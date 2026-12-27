import json
from collections.abc import Callable
from typing import Any

import pytest
from django.urls import reverse

from datenstrecke.assistant.providers.openai import OpenAICompatible
from datenstrecke.assistant.services.language_models import language_model_set


@pytest.fixture
def speaks(monkeypatch) -> Callable[..., None]:
    """Puts a function in the place of the language model. It gets the messages and yields the pieces of an answer."""

    def put(answer: Callable[..., Any]) -> None:
        from pydantic_ai.models.function import FunctionModel

        monkeypatch.setattr(OpenAICompatible, "build", lambda self, http: FunctionModel(stream_function=answer))

    return put


@pytest.fixture
def gpt(shop):
    config = {"model": "gpt", "base_url": "https://models.example.com/v1"}
    return language_model_set(
        project=shop, name="gpt", type="openai", config=config, secrets={"api_key": "k"}, sees_rows=False
    )


@pytest.fixture
def ask(client_of) -> Callable[..., list[dict[str, Any]]]:
    """Sends messages to a conversation and gives the chunks of the answer."""

    def send(user: Any, id: str, *messages: dict[str, Any], **options: Any) -> list[dict[str, Any]]:
        body = {"language_model": "gpt", "editing": True, "messages": list(messages), **options}
        address = reverse("api:assistant:answer-create", args=["shop", id])
        response = client_of(user).post(address, body, format="json")
        assert response.status_code == 200, response.json()
        text = b"".join(response.streaming_content).decode()
        lines = [line.removeprefix("data: ") for line in text.splitlines() if line.startswith("data: ")]
        return [json.loads(line) for line in lines if line != "[DONE]"]

    return send
