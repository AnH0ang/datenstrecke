from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any, ClassVar, Self
from urllib.parse import urlsplit

from django.conf import settings
from pydantic import Field, model_validator

from datenstrecke.core.family import BaseTyped
from datenstrecke.integrations.outgoing import proxy_get

if TYPE_CHECKING:
    from httpx2 import AsyncClient
    from pydantic_ai.models import Model

PATIENCE = 300
"""Seconds until the next piece of an answer. A local model can take minutes to read a long conversation."""


class BaseProvider(BaseTyped, ABC):
    """Where a language model is, and how to talk to it.

    Pydantic AI takes seconds to import, so only what talks to a model does it.
    """

    registry: ClassVar[dict[str, Any]] = {}
    secrets: ClassVar[tuple[str, ...]] = ("api_key", "headers")
    home: ClassVar[str] = ""
    """The address when none is given."""

    model: str = Field(min_length=1)
    base_url: str = ""
    api_key: str = ""
    headers: dict[str, str] = {}

    @property
    def address(self) -> str:
        return self.base_url or self.home

    @model_validator(mode="after")
    def address_check(self) -> Self:
        parts = urlsplit(self.address)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ValueError("The address starts with https:// or http://")
        if settings.LANGUAGE_MODEL_HOSTS and parts.hostname not in settings.LANGUAGE_MODEL_HOSTS:
            raise ValueError(f"This installation does not allow models at {parts.hostname}")
        return self

    @asynccontextmanager
    async def connect(self, *, provided: bool = False) -> AsyncGenerator["Model"]:
        """The model, for as long as the block runs. One that the installation provides can be in a network that is
        closed to projects."""
        from httpx2 import AsyncClient, Timeout

        proxy = None if provided else proxy_get()
        async with AsyncClient(timeout=Timeout(PATIENCE, connect=10), headers=self.headers, proxy=proxy) as http:
            yield self.build(http)

    @abstractmethod
    def build(self, http: "AsyncClient") -> "Model":
        """The model of Pydantic AI."""
