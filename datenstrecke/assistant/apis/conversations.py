import uuid

from django.http import StreamingHttpResponse
from drf_spectacular.types import OpenApiTypes
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.scopes import scope_granted
from datenstrecke.api.base import BaseApi
from datenstrecke.api.pagination import Pagination, get_paginated_response
from datenstrecke.api.request import Request
from datenstrecke.assistant.selectors import (
    conversation_get,
    conversation_latest,
    conversation_list,
    conversation_messages,
    language_model_get,
)
from datenstrecke.assistant.services.answers import answer_stream
from datenstrecke.assistant.services.conversations import conversation_delete, conversation_update
from datenstrecke.projects.models import MAIN
from datenstrecke.projects.selectors.files import agents_file_get
from datenstrecke.projects.selectors.projects import project_get


class ConversationPagination(Pagination):
    ordering = "-updated_at"


class ConversationListApi(BaseApi):
    """The conversations of the caller with the assistant, the newest first. Nobody else sees them."""

    scope = Scope.ASSISTANT_USE
    pagination_class = ConversationPagination

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        title = serializers.CharField(help_text="Empty for a conversation from before they had one")
        created_at = serializers.DateTimeField()
        updated_at = serializers.DateTimeField(help_text="When something was last said")

    def get(self, request: Request, project: str) -> Response:
        return get_paginated_response(
            pagination_class=self.pagination_class,
            serializer_class=self.OutputSerializer,
            queryset=conversation_list(project=project_get(slug=project), user=request.user),
            request=request,
            view=self,
        )


class ConversationGetApi(BaseApi):
    """One conversation of the caller with all of its messages."""

    scope = Scope.ASSISTANT_USE

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        title = serializers.CharField()
        messages = serializers.ListField(child=serializers.DictField(), help_text="Messages of the AI SDK")

    def get(self, request: Request, project: str, conversation: uuid.UUID) -> Response:
        found = conversation_get(project=project_get(slug=project), user=request.user, id=str(conversation))
        messages = conversation_messages(conversation=found)
        data = self.OutputSerializer({"id": found.id, "title": found.title, "messages": messages}).data
        return Response(data)


class ConversationUpdateApi(BaseApi):
    """Give a conversation of the caller another name."""

    scope = Scope.ASSISTANT_USE

    class InputSerializer(serializers.Serializer):
        title = serializers.CharField(max_length=200)

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        title = serializers.CharField()

    def post(self, request: Request, project: str, conversation: uuid.UUID) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        found = conversation_get(project=project_get(slug=project), user=request.user, id=str(conversation))
        updated = conversation_update(conversation=found, **serializer.validated_data)
        data = self.OutputSerializer(updated).data
        return Response(data)


class ConversationLatestApi(BaseApi):
    """What the caller and the assistant said last, to go on with it."""

    scope = Scope.ASSISTANT_USE

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField(allow_null=True, help_text="null before the first message")
        messages = serializers.ListField(child=serializers.DictField(), help_text="Messages of the AI SDK")

    def get(self, request: Request, project: str) -> Response:
        found = conversation_latest(project=project_get(slug=project), user=request.user)
        messages = conversation_messages(conversation=found) if found else []
        data = self.OutputSerializer({"id": found.id if found else None, "messages": messages}).data
        return Response(data)


class ConversationDeleteApi(BaseApi):
    """Delete a conversation of the caller with all of its messages."""

    scope = Scope.ASSISTANT_USE

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, project: str, conversation: uuid.UUID) -> Response:
        found = conversation_get(project=project_get(slug=project), user=request.user, id=str(conversation))
        conversation_delete(conversation=found)
        data = self.OutputSerializer({"deleted": True}).data
        return Response(data)


class AnswerCreateApi(BaseApi):
    """One step of an answer, as a stream for the AI SDK. The first message creates the conversation."""

    scope = Scope.ASSISTANT_USE
    responses = {(200, "text/event-stream"): OpenApiTypes.STR}

    class InputSerializer(serializers.Serializer):
        language_model = serializers.CharField()
        editing = serializers.BooleanField(help_text="Whether the assistant gets the tools that change the flow")
        branch = serializers.CharField(default=MAIN, help_text="The branch that is open. Its AGENTS.md goes along")
        trigger = serializers.ChoiceField(choices=["submit-message", "regenerate-message"], default="submit-message")
        messageId = serializers.CharField(required=False, help_text="The message to answer again")
        messages = serializers.ListField(child=serializers.DictField(), help_text="Messages of the AI SDK")

    def post(self, request: Request, project: str, conversation: uuid.UUID) -> StreamingHttpResponse:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        found, values = project_get(slug=project), dict(serializer.validated_data)
        name, editing, branch = values.pop("language_model"), values.pop("editing"), values.pop("branch")
        # The assistant reads nothing that the person could not.
        may_read = scope_granted(
            user=request.user, scope=Scope.FLOW_READ, project=project, environment="", token=request.auth
        )
        pieces = answer_stream(
            project=found,
            user=request.user,
            language_model=language_model_get(project=found, name=name),
            editing=editing,
            rules=agents_file_get(project=found, ref=branch).text if may_read else "",
            question={"id": str(conversation), **values},
        )
        response = StreamingHttpResponse(pieces, content_type="text/event-stream")
        response["x-vercel-ai-ui-message-stream"] = "v1"
        # Caddy compresses text, and would hold pieces back to do so.
        response["Cache-Control"] = "no-cache, no-transform"
        return response
