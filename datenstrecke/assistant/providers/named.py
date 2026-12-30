from typing import TYPE_CHECKING, Any, Literal

from pydantic import Field

from datenstrecke.assistant.providers.base import BaseProvider

if TYPE_CHECKING:
    from httpx2 import AsyncClient
    from pydantic_ai.models import Model
    from pydantic_ai.providers import Provider


class Named(BaseProvider):
    """Any other provider that Pydantic AI knows, by its name there. Only the settings of the installation name one."""

    type: Literal["named"] = "named"
    provider: str = Field(min_length=1)
    options: dict[str, str] = {}

    @property
    def address(self) -> str:
        """Where the provider is. Only Pydantic AI knows, and it refuses options that are wrong or missing."""
        from pydantic_ai.exceptions import UserError

        try:
            return self.provider_build().base_url
        except (ImportError, TypeError, UserError) as error:
            raise ValueError(str(error)) from error

    def build(self, http: "AsyncClient") -> "Model":
        from pydantic_ai.models import infer_model

        return infer_model(f"{self.provider}:{self.model}", lambda _name: self.provider_build(http_client=http))

    def provider_build(self, **more: Any) -> "Provider[Any]":
        from pydantic_ai.providers import infer_provider_class

        return infer_provider_class(self.provider)(**self.options, **more)
