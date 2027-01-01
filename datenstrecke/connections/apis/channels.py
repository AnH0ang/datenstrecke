from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.common.utils import get_object
from datenstrecke.connections.models import Channel
from datenstrecke.connections.selectors import channel_list
from datenstrecke.connections.services.channels import channel_delete, channel_send, channel_set
from datenstrecke.projects.selectors.projects import project_get


class ChannelListApi(BaseApi):
    """Where the notifications of a project can go, and how the last message to each channel ended."""

    scope = Scope.CONNECTION_READ

    class OutputSerializer(serializers.Serializer):
        channels = inline_serializer(
            many=True,
            fields={
                "name": serializers.CharField(),
                "kind": serializers.CharField(),
                "target": serializers.CharField(),
                "sent_at": serializers.DateTimeField(allow_null=True),
                "send_error": serializers.CharField(),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        data = self.OutputSerializer({"channels": channel_list(project=project_get(slug=project))}).data
        return Response(data)


class ChannelSetApi(BaseApi):
    """Create or change a channel for notifications. The address of a webhook keeps its value when it is left out."""

    scope = Scope.CONNECTION_WRITE

    class InputSerializer(serializers.Serializer):
        kind = serializers.ChoiceField(choices=Channel.Kind.choices)
        target = serializers.CharField(max_length=500, allow_blank=True, default="", help_text="An e-mail address")
        url = serializers.CharField(max_length=2000, allow_blank=True, default="", write_only=True)

    class OutputSerializer(serializers.Serializer):
        name = serializers.CharField()
        kind = serializers.CharField()
        target = serializers.CharField()
        sent_at = serializers.DateTimeField(allow_null=True)
        send_error = serializers.CharField()

    def post(self, request: Request, project: str, name: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        channel = channel_set(project=project_get(slug=project), name=name, **serializer.validated_data)
        data = self.OutputSerializer(channel).data
        return Response(data)


class ChannelDeleteApi(BaseApi):
    """Delete a channel. A manifest that still names it is no error, and the notifications to it end."""

    scope = Scope.CONNECTION_WRITE

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, project: str, name: str) -> Response:
        channel_delete(channel=get_object(Channel, project__slug=project, name=name))
        data = self.OutputSerializer({"deleted": True}).data
        return Response(data)


class ChannelTestApi(BaseApi):
    """Send a test message to a channel. When that fails, `send_error` in the answer says why."""

    scope = Scope.CONNECTION_WRITE

    class OutputSerializer(serializers.Serializer):
        name = serializers.CharField()
        kind = serializers.CharField()
        target = serializers.CharField()
        sent_at = serializers.DateTimeField(allow_null=True)
        send_error = serializers.CharField()

    def post(self, request: Request, project: str, name: str) -> Response:
        channel = get_object(Channel, project__slug=project, name=name)
        text = f"{request.user.label} sent a test message from datenstrecke"
        channel_send(channel=channel, title=f"{project}: test message", text=text, event={"event": "test"})
        data = self.OutputSerializer(channel).data
        return Response(data)
