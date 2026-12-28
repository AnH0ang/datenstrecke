from collections.abc import AsyncIterator

import structlog
from pydantic_ai.ui.vercel_ai import VercelAIAdapter, VercelAIEventStream
from pydantic_ai.ui.vercel_ai.response_types import BaseChunk

from datenstrecke.server.domain.assistant.problems import problem_of
from datenstrecke.server.lib.exceptions import ApplicationError

logger = structlog.get_logger(__name__)


class StudioEventStream(VercelAIEventStream):
    async def on_error(self, error: Exception) -> AsyncIterator[BaseChunk]:
        """An error that ends the answer, in words for the person who reads it."""
        logger.warning("assistant failed", error=str(error))
        async for chunk in super().on_error(ApplicationError(problem_of(error))):
            yield chunk


class StudioAdapter(VercelAIAdapter):
    def build_event_stream(self) -> StudioEventStream:
        return StudioEventStream(self.run_input, accept=self.accept, sdk_version=self.sdk_version)
