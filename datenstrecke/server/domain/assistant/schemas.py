from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

import msgspec
from msgspec import UNSET, Meta, UnsetType

from datenstrecke.server.lib.schema import Input, Output, Text

ProviderType = Literal["openai", "anthropic"]


class LanguageModelConfig(Output):
    model: str
    base_url: str = ""


class LanguageModel(Output, kw_only=True):
    """A language model that the assistant of a project can use. Of a secret, only the name is shown."""

    name: str
    type: ProviderType
    config: LanguageModelConfig
    secret_names: list[str] = msgspec.field(name="secrets")
    sees_rows: bool
    tested_at: datetime | None
    test_error: str


class LanguageModelList(Output):
    language_models: list[LanguageModel]


class LanguageModelInput(Input):
    type: ProviderType
    model: Annotated[str, Meta(min_length=1, max_length=200, description="The name that the server knows it by")]
    base_url: Annotated[str, Meta(max_length=500)] = ""
    api_key: Annotated[str, Meta(max_length=2000)] = ""
    headers: Annotated[dict[str, str], Meta(description="Sent with every request")] = {}
    sees_rows: Annotated[bool, Meta(description="Whether rows and values may be sent to it")] = False


class LanguageModelTest(Output):
    ok: bool
    error: str


class Conversation(Output):
    """What the caller and the assistant said."""

    id: Annotated[UUID | None, Meta(description="null before the first message")]
    messages: Annotated[list[dict[str, Any]], Meta(description="Messages of the AI SDK")]


class Question(msgspec.Struct, rename={"message_id": "messageId"}):
    """What the hook of the Studio sends: the new message, or the results of tools."""

    language_model: Text
    editing: Annotated[bool, Meta(description="Whether the assistant gets the tools that change the flow")]
    messages: Annotated[list[dict[str, Any]], Meta(description="Messages of the AI SDK")]
    trigger: Literal["submit-message", "regenerate-message"] = "submit-message"
    message_id: Annotated[str, Meta(description="The message to answer again")] | UnsetType = UNSET
