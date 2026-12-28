from typing import TYPE_CHECKING, ClassVar, Literal

from pydantic import Field

from datenstrecke.server.domain.assistant.providers.base import BaseProvider

if TYPE_CHECKING:
    from httpx2 import AsyncClient
    from pydantic_ai.models import Model


class Anthropic(BaseProvider):
    """The API of Anthropic, which caches what repeats in a conversation and returns the thoughts of a model."""

    home: ClassVar[str] = "https://api.anthropic.com"

    type: Literal["anthropic"] = "anthropic"
    api_key: str = Field(min_length=1)

    def build(self, http: "AsyncClient") -> "Model":
        from pydantic_ai.models.anthropic import AnthropicModel, AnthropicModelSettings
        from pydantic_ai.providers.anthropic import AnthropicProvider

        provider = AnthropicProvider(api_key=self.api_key, base_url=self.address, http_client=http)
        # The instructions and the messages so far are the same in every step, and cost a tenth from the cache.
        saving = AnthropicModelSettings(anthropic_cache_instructions=True, anthropic_cache_messages=True)
        return AnthropicModel(self.model, provider=provider, settings=saving)
