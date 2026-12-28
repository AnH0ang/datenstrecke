import json
from collections.abc import AsyncIterator
from typing import TYPE_CHECKING, Any
from uuid import UUID

import msgspec
import structlog
from pydantic import ValidationError

from datenstrecke.server.db import models as m
from datenstrecke.server.domain.assistant.instructions import instructions_get, schema_parts
from datenstrecke.server.domain.assistant.schemas import Question
from datenstrecke.server.domain.assistant.services.language_models import provider_get
from datenstrecke.server.domain.assistant.tools import TOOLS
from datenstrecke.server.lib.exceptions import ApplicationError

if TYPE_CHECKING:
    from pydantic_ai.models import Model

logger = structlog.get_logger(__name__)


def answer_stream(
    *, project: m.Project, user: m.User, language_model: m.LanguageModel, conversation: UUID, question: Question
) -> AsyncIterator[str]:
    """One step of an answer, in the stream protocol of the AI SDK.

    An answer that calls tools ends there. The Studio runs them and asks again with the results.
    """
    from pydantic_ai import UsageLimits

    from datenstrecke.server.domain.assistant.adapter import StudioAdapter
    from datenstrecke.server.domain.assistant.store import DatabaseStore

    provider = provider_get(language_model.type, language_model.config, language_model.secrets)
    asked = msgspec.to_builtins(question)
    del asked["language_model"], asked["editing"]
    try:
        run_input = StudioAdapter.build_run_input(json.dumps({"id": str(conversation), **asked}).encode())
    except ValidationError as error:
        raise ApplicationError("These are no messages of the AI SDK", code="invalid_messages") from error

    async def pieces() -> AsyncIterator[str]:
        async with provider.connect() as model:
            adapter = StudioAdapter(
                agent=agent_build(model=model, editing=question.editing, sees_rows=language_model.sees_rows),
                run_input=run_input,
                sdk_version=7,
                # Nobody can attach files, so nobody can make the server fetch one either.
                allowed_file_url_schemes=frozenset(),
                conversation_store=DatabaseStore(project=project, user=user),
            )
            # The Studio counts the steps of one message. This limit would count those of the whole conversation.
            steps = adapter.run_stream(usage_limits=UsageLimits(request_limit=None))
            async for piece in adapter.encode_stream(steps):
                yield piece

    logger.info("assistant answers", project=project.slug, language_model=language_model.name, editing=question.editing)
    return pieces()


def agent_build(*, model: "Model", editing: bool, sees_rows: bool) -> Any:
    from pydantic_ai import Agent, DeferredToolRequests, ModelRetry
    from pydantic_ai.toolsets import ExternalToolset

    offered = [tool for tool in TOOLS if (editing or not tool.changes) and (sees_rows or not tool.shows_rows)]

    def schema_get(parts: list[str]) -> str:
        """The fields of transforms, ops, checks and datasets, as JSON Schema.

        Args:
            parts: Names from the list in your instructions, such as Query, Join and Unique
        """
        try:
            return schema_parts(parts)
        except ApplicationError as error:
            raise ModelRetry(error.message) from error

    return Agent(
        model,
        output_type=[str, DeferredToolRequests],
        instructions=instructions_get(editing=editing, sees_rows=sees_rows),
        tools=[schema_get],
        toolsets=[ExternalToolset([tool.definition() for tool in offered])],
    )
