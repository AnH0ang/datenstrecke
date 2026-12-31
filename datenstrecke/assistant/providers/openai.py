from typing import TYPE_CHECKING, ClassVar, Literal

from pydantic import Field

from datenstrecke.assistant.providers.base import BaseProvider

if TYPE_CHECKING:
    from httpx2 import AsyncClient
    from pydantic_ai.models import Model


class OpenAICompatible(BaseProvider):
    """OpenAI, and everything that speaks its Chat Completions API: Azure, OpenRouter, Ollama, vLLM and more."""

    home: ClassVar[str] = "https://api.openai.com/v1"

    type: Literal["openai"] = "openai"
    base_url: str = Field(min_length=1)

    def build(self, http: "AsyncClient") -> "Model":
        from pydantic_ai.models.openai import OpenAIChatModel
        from pydantic_ai.providers.openai_compatible import OpenAICompatibleProvider

        provider = OpenAICompatibleProvider(
            "language-model", base_url=self.base_url, api_key=self.api_key or None, http_client=http
        )
        return OpenAIChatModel(self.model, provider=provider)
