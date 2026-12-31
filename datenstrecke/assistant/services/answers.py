import json
from collections.abc import AsyncIterator, Iterator
from threading import BoundedSemaphore
from typing import TYPE_CHECKING, Any

import structlog
from django.conf import settings
from django.utils.translation import gettext_noop as _
from pydantic import ValidationError

from datenstrecke.assistant.instructions import instructions_get, schema_parts
from datenstrecke.assistant.models import LanguageModel
from datenstrecke.assistant.relay import Relay
from datenstrecke.assistant.selectors import provider_get
from datenstrecke.assistant.services.conversations import title_of
from datenstrecke.assistant.tools import TOOLS
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.organizations.models import UsageRecord
from datenstrecke.organizations.services.limits import limit_tokens_check
from datenstrecke.organizations.services.usage import usage_add
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User

if TYPE_CHECKING:
    from pydantic_ai.models import Model

logger = structlog.get_logger(__name__)

SEATS = BoundedSemaphore(settings.ASSISTANT_ANSWERS)
"""Each answer holds a thread of the API while the model writes, and the rest of the Studio needs some too."""


def answer_stream(
    *,
    project: Project,
    user: User,
    language_model: LanguageModel,
    editing: bool,
    rules: str,
    question: dict[str, Any],
) -> Iterator[str]:
    """One step of an answer, in the stream protocol of the AI SDK.

    `question` is what the hook of the Studio sends: the conversation, and the new message or the results of tools. An
    answer that calls tools ends there. The Studio runs them and asks again with the results. `rules` are the ones of
    the project. They change what the model is told, and never which tools it gets.
    """
    from pydantic_ai import RunUsage, UsageLimits

    from datenstrecke.assistant.adapter import StudioAdapter
    from datenstrecke.assistant.meter import MeteredModel
    from datenstrecke.assistant.store import DatabaseStore

    provider = provider_get(type=language_model.type, config=language_model.config, secrets=language_model.secrets)
    try:
        run_input = StudioAdapter.build_run_input(json.dumps(question).encode())
    except ValidationError as error:
        raise ApplicationError(_("These are no messages of the AI SDK"), code="invalid_messages") from error
    held = project.conversations.filter(user=user, id=question["id"], sees_rows=True)
    if not language_model.sees_rows and held.exists():
        message = _("This chat can hold rows, which {name} may not see. Start a new chat")
        raise ApplicationError(message, code="rows_in_conversation", values={"name": language_model.name})
    if language_model.provided:
        limit_tokens_check(organization=project.organization)
    relay, spent = Relay(), RunUsage()

    async def pieces() -> AsyncIterator[str]:
        async with provider.connect(provided=language_model.provided) as model:
            adapter = StudioAdapter(
                agent=agent_build(
                    model=MeteredModel(model, spent),
                    editing=editing,
                    sees_rows=language_model.sees_rows,
                    rules=rules,
                ),
                run_input=run_input,
                sdk_version=7,
                # Nobody can attach files, so nobody can make the server fetch one either.
                allowed_file_url_schemes=frozenset(),
                conversation_store=DatabaseStore(
                    project=project,
                    user=user,
                    relay=relay,
                    title=title_of(question["messages"]),
                    sees_rows=language_model.sees_rows,
                ),
            )
            # The Studio counts the steps of one message. This limit would count those of the whole conversation.
            steps = adapter.run_stream(usage_limits=UsageLimits(request_limit=None))
            async for piece in adapter.encode_stream(steps):
                yield piece

    def seated() -> Iterator[str]:
        if not SEATS.acquire(blocking=False):
            problem = "The assistant is busy with other people. Try again in a moment"
            yield f"data: {json.dumps({'type': 'error', 'errorText': problem})}\n\n"
            return
        try:
            yield from relay.read(pieces())
        finally:
            SEATS.release()
            # Here, a reader that went away has paid for what it got as well.
            if spent.total_tokens:
                usage_add(
                    project=project,
                    kind=UsageRecord.Kind.TOKENS,
                    detail=language_model.name,
                    amount=spent.total_tokens,
                    metered=language_model.provided,
                )

    logger.info("assistant answers", project=project.slug, language_model=language_model.name, editing=editing)
    return seated()


def agent_build(*, model: "Model", editing: bool, sees_rows: bool, rules: str) -> Any:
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
        instructions=instructions_get(editing=editing, sees_rows=sees_rows, rules=rules),
        tools=[schema_get],
        toolsets=[ExternalToolset([tool.definition() for tool in offered])],
    )
