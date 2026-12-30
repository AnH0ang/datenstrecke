from typing import TYPE_CHECKING, Literal

from django.conf import settings
from pydantic import Field

from datenstrecke.assistant.providers.base import BaseProvider

if TYPE_CHECKING:
    from httpx2 import AsyncClient
    from pydantic_ai.models import Model


class OpenAICompatible(BaseProvider):
    """OpenAI, and everything that speaks its Chat Completions API: Azure, OpenRouter, Ollama, vLLM and more."""

    type: Literal["openai"] = "openai"
    base_url: str = Field(min_length=1)

    def build(self, http: "AsyncClient") -> "Model":
        from pydantic_ai.models.openai import OpenAIChatModel, OpenAIChatModelSettings
        from pydantic_ai.providers.openai_compatible import OpenAICompatibleProvider

        provider = OpenAICompatibleProvider(
            "language-model", base_url=self.base_url, api_key=self.api_key or None, http_client=http
        )
        # The model of `just dev --ollama` runs without a graphics card, where its thoughts would take minutes.
        hasty = OpenAIChatModelSettings(openai_reasoning_effort="none")
        return OpenAIChatModel(
            self.model, provider=provider, settings=hasty if self.base_url == settings.OLLAMA_URL else None
        )
