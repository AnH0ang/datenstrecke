import json
from collections.abc import Callable
from typing import Any

import pytest

from datenstrecke.server.domain.assistant.providers.openai import OpenAICompatible
from datenstrecke.server.domain.assistant.schemas import LanguageModelInput
from datenstrecke.server.domain.assistant.services.language_models import LanguageModelService


@pytest.fixture
def speaks(monkeypatch) -> Callable[..., None]:
    """Puts a function in the place of the language model. It gets the messages and yields the pieces of an answer."""

    def put(answer: Callable[..., Any]) -> None:
        from pydantic_ai.models.function import FunctionModel

        monkeypatch.setattr(OpenAICompatible, "build", lambda self, http: FunctionModel(stream_function=answer))

    return put


@pytest.fixture
async def gpt(shop, db_session):
    data = LanguageModelInput(type="openai", model="gpt", base_url="https://models.example.com/v1", api_key="k")
    found = await LanguageModelService(db_session).define(shop, "gpt", data)
    await db_session.commit()
    return found


@pytest.fixture
def ask(client_of) -> Callable[..., Any]:
    """Sends messages to a conversation and gives the chunks of the answer."""

    async def send(user: Any, id: str, *messages: dict[str, Any], **options: Any) -> list[dict[str, Any]]:
        body = {"language_model": "gpt", "editing": True, "messages": list(messages), **options}
        client = await client_of(user)
        response = await client.post(f"/projects/shop/conversations/{id}/answers", json=body)
        assert response.status_code == 200, response.text
        lines = [line.removeprefix("data: ") for line in response.text.splitlines() if line.startswith("data: ")]
        return [json.loads(line) for line in lines if line != "[DONE]"]

    return send
