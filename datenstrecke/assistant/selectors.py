from dataclasses import asdict
from typing import Any

from django.db.models import QuerySet
from django.utils.translation import gettext_noop as _
from pydantic import ValidationError

from datenstrecke.assistant.models import Conversation, LanguageModel
from datenstrecke.assistant.providers import BaseProvider
from datenstrecke.assistant.usage import usages_read
from datenstrecke.common.utils import get_object
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User


def language_model_list(*, project: Project) -> QuerySet[LanguageModel]:
    return project.language_models.order_by("name")


def language_model_get(*, project: Project, name: str) -> LanguageModel:
    return get_object(project.language_models, name=name)


def provider_get(*, type: str, config: dict[str, Any], secrets: dict[str, Any]) -> BaseProvider:
    """What talks to a language model, or an error that names the field that is wrong."""
    if type not in BaseProvider.registry:
        raise ApplicationError(_("Unknown type {type}"), code="unknown_type", values={"type": type})
    try:
        return BaseProvider.parse({"type": type, **config, **secrets})
    except ValidationError as error:
        first = error.errors()[0]
        # An error of the whole definition, such as an address that is not allowed, names no field.
        field = next((f"{part}: " for part in first["loc"][1:]), "")
        raise ApplicationError(field + first["msg"].removeprefix("Value error, "), code="invalid_model") from error


def conversation_list(*, project: Project, user: User) -> QuerySet[Conversation]:
    """What somebody talked about with the assistant, without what was said."""
    return project.conversations.filter(user=user).defer("record")


def conversation_latest(*, project: Project, user: User) -> Conversation | None:
    """The conversation that somebody goes on with, also in another browser."""
    return project.conversations.filter(user=user).order_by("-updated_at").first()


def conversation_get(*, project: Project, user: User, id: str) -> Conversation:
    return get_object(project.conversations.filter(user=user), id=id)


def conversation_messages(*, conversation: Conversation) -> list[dict[str, Any]]:
    """The messages as the AI SDK of the Studio knows them, each with what its answer took up to there."""
    from pydantic_ai.ui.vercel_ai import VercelAIAdapter

    from datenstrecke.assistant.store import ENTRY, RECORD

    entries = {str(item.id): ENTRY.validate_json(item.content) for item in conversation.messages.all()}
    messages, at = [], RECORD.validate_json(conversation.record).head_id
    while at:
        messages.append(entries[at].message)
        at = entries[at].parent_id
    messages.reverse()
    for response, usage in usages_read(messages):
        response.metadata = {**(response.metadata or {}), "usage": asdict(usage)}
    shown = VercelAIAdapter.dump_messages(messages, sdk_version=7)
    return [message.model_dump(mode="json", by_alias=True, exclude_none=True) for message in shown]
