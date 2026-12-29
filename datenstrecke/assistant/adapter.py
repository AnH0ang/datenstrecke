from collections.abc import AsyncIterator
from dataclasses import asdict

import structlog
from pydantic_ai.run import AgentRunResultEvent
from pydantic_ai.ui.vercel_ai import VercelAIAdapter, VercelAIEventStream
from pydantic_ai.ui.vercel_ai.response_types import BaseChunk, MessageMetadataChunk

from datenstrecke.assistant.problems import problem_of
from datenstrecke.assistant.usage import usages_read
from datenstrecke.core.exceptions import ApplicationError

logger = structlog.get_logger(__name__)


class StudioEventStream(VercelAIEventStream):
    async def handle_run_result(self, event: AgentRunResultEvent) -> AsyncIterator[BaseChunk]:
        """Says what the answer took so far. The Studio keeps the newest number, so this one covers the steps before."""
        async for chunk in super().handle_run_result(event):
            if isinstance(chunk, MessageMetadataChunk):
                *_, (_, usage) = usages_read(event.result.all_messages())
                chunk.message_metadata["usage"] = asdict(usage)
            yield chunk

    async def on_error(self, error: Exception) -> AsyncIterator[BaseChunk]:
        """An error that ends the answer, in words for the person who reads it."""
        logger.warning("assistant failed", error=str(error))
        async for chunk in super().on_error(ApplicationError(problem_of(error))):
            yield chunk


class StudioAdapter(VercelAIAdapter):
    def build_event_stream(self) -> StudioEventStream:
        return StudioEventStream(self.run_input, accept=self.accept, sdk_version=self.sdk_version)
