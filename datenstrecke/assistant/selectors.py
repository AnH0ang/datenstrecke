import re
from dataclasses import asdict
from typing import Any

from django.conf import settings
from django.db.models import QuerySet
from django.utils.translation import gettext_noop as _
from pydantic import ValidationError

from datenstrecke.assistant.models import Conversation, LanguageModel
from datenstrecke.assistant.providers import BaseProvider
from datenstrecke.assistant.usage import usages_read
from datenstrecke.common.utils import get_object
from datenstrecke.core.exceptions import ApplicationError, NotFoundError
from datenstrecke.projects.models import Project
from datenstrecke.users.models import User


def language_model_list(*, project: Project) -> list[LanguageModel]:
    """The models that a project connected itself, and after them the ones that the installation provides.

    A model of the project hides a provided one with the same name.
    """
    own = list(project.language_models.order_by("name"))
    names = {language_model.name for language_model in own}
    return [*own, *(item for item in language_model_list_provided(project=project) if item.name not in names)]


def language_model_list_provided(*, project: Project) -> list[LanguageModel]:
    """The models from the settings of the installation, which are stored nowhere."""
    provider, options = settings.ASSISTANT_PROVIDER, settings.ASSISTANT_OPTIONS
    if not provider:
        return []
    secrets: dict[str, Any]
    if known := BaseProvider.registry.get(provider):
        type, secrets = provider, options
        config = {"base_url": options.get("base_url") or known.home}
    else:
        # A project cannot connect this one itself. Pydantic AI knows how to talk to it, and where it is.
        type, secrets = "named", {"options": options}
        config = {"base_url": options.get("base_url", ""), "provider": provider}
    return [
        LanguageModel(
            project=project,
            # The name is a part of addresses, and `openai/gpt-5.5` would be two of them.
            name=re.sub(r"[^a-z0-9_-]+", "-", model.lower()),
            type=type,
            config={"model": model, **config},
            secrets=secrets,
            sees_rows=settings.ASSISTANT_SEES_ROWS,
        )
        for model in settings.ASSISTANT_MODELS
    ]


def language_model_get(*, project: Project, name: str) -> LanguageModel:
    for language_model in language_model_list(project=project):
        if language_model.name == name:
            return language_model
    raise NotFoundError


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
