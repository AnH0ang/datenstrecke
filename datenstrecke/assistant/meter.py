"""Counts the tokens of an answer at the model, where every request passes, also one that is cut off."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

from pydantic_ai.models import Model, StreamedResponse
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.usage import RunUsage


class MeteredModel(WrapperModel):
    """A model that adds what the requests to it take. An answer consists of streams only."""

    def __init__(self, wrapped: Model, spent: RunUsage) -> None:
        super().__init__(wrapped)
        self.spent = spent

    @asynccontextmanager
    async def request_stream(self, *args: Any, **options: Any) -> AsyncGenerator[StreamedResponse]:
        async with super().request_stream(*args, **options) as stream:
            try:
                yield stream
            finally:
                self.spent.incr(stream.usage)
