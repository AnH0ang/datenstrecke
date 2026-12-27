from typing import Any

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.connections.models import Binding, Channel, Connection
from datenstrecke.connections.selectors import channel_list, connection_get, connection_list, connection_users
from datenstrecke.connections.services import (
    channel_delete,
    channel_send,
    channel_set,
    connection_delete,
    connection_set,
    connection_tested,
)
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.flows.services import task_run
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, PROD, branch_of
from datenstrecke.projects.selectors import project_get


class ConnectionListApi(BaseApi):
    scope = Scope.CONNECTION_READ

    class OutputSerializer(serializers.Serializer):
        class ConnectionSerializer(serializers.Serializer):
            class BindingSerializer(serializers.Serializer):
                kind = serializers.CharField()
                type = serializers.CharField()
                config = serializers.DictField()
                secrets = serializers.ListField(child=serializers.CharField(), source="secret_names")
                tested_at = serializers.DateTimeField(allow_null=True)
                test_error = serializers.CharField()

            name = serializers.CharField()
            description = serializers.CharField()
            bindings = BindingSerializer(many=True, source="bindings.all")
            used_by = serializers.SerializerMethodField()

            def get_used_by(self, connection: Connection) -> list[str]:
                return self.context.get("used", {}).get(connection.name, [])

        connections = ConnectionSerializer(many=True)

    def get(self, request: Request, project: str) -> Response:
        found = project_get(slug=project)
        used = connection_users(project=found)
        return self.answer({"connections": connection_list(project=found)}, context={"used": used})


class ConnectionSetApi(BaseApi):
    """Define a connection and its bindings. A secret that is left out keeps its value."""

    scope = Scope.CONNECTION_WRITE

    class InputSerializer(serializers.Serializer):
        description = serializers.CharField(max_length=200, allow_blank=True, default="")
        prod = serializers.DictField(allow_null=True, required=False)
        dev = serializers.DictField(allow_null=True, required=False)

    class OutputSerializer(serializers.Serializer):
        class BindingSerializer(serializers.Serializer):
            kind = serializers.CharField()
            type = serializers.CharField()
            config = serializers.DictField()
            secrets = serializers.ListField(child=serializers.CharField(), source="secret_names")
            tested_at = serializers.DateTimeField(allow_null=True)
            test_error = serializers.CharField()

        name = serializers.CharField()
        description = serializers.CharField()
        bindings = BindingSerializer(many=True, source="bindings.all")
        used_by = serializers.SerializerMethodField()

        def get_used_by(self, connection: Connection) -> list[str]:
            return self.context.get("used", {}).get(connection.name, [])

    def post(self, request: Request, project: str, name: str) -> Response:
        values = self.read(request)
        bindings: dict[str, Any] = {kind: values[kind] for kind in ("prod", "dev") if kind in values}
        found = project_get(slug=project)
        connection = connection_set(project=found, name=name, description=values["description"], bindings=bindings)
        return self.answer(connection, context={"used": connection_users(project=found)})


class ConnectionDeleteApi(BaseApi):
    scope = Scope.CONNECTION_WRITE

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, project: str, name: str) -> Response:
        connection_delete(connection=connection_get(project=project_get(slug=project), name=name))
        return self.answer({"deleted": True})


def environment_for(project: str, kind: str) -> str:
    """An environment that uses the bindings of a kind: `prod`, or any branch."""
    if kind == PROD:
        return PROD
    branches = [branch.name for branch in repositories.branch_list(project) if branch.name != MAIN]
    if not branches:
        raise ApplicationError("Create a branch first. Dev bindings are used on branches", code="no_branch")
    return branches[0]


class ConnectionTestApi(BaseApi):
    """List the root of a connection, from a worker."""

    scope = Scope.CONNECTION_WRITE

    class InputSerializer(serializers.Serializer):
        kind = serializers.ChoiceField(choices=Binding.Kind.choices)

    class OutputSerializer(serializers.Serializer):
        ok = serializers.BooleanField()
        error = serializers.CharField()
        entries = serializers.IntegerField()

    def post(self, request: Request, project: str, name: str) -> Response:
        kind, found = self.read(request)["kind"], project_get(slug=project)
        connection = connection_get(project=found, name=name)
        environment, error, entries = environment_for(project, kind), "", 0
        try:
            answer = task_run(project=found, environment=environment, task="browse", connection=name)
            entries = len(answer["entries"])
        except ApplicationError as failure:
            if failure.code in ("pool_offline", "temporal_offline"):
                raise
            error = failure.message
        connection_tested(connection=connection, kind=kind, error=error)
        return self.answer({"ok": not error, "error": error, "entries": entries})


class ConnectionBrowseApi(BaseApi):
    """Files and tables of a connection, for the source form."""

    scope = Scope.CONNECTION_USE
    parameters = [OpenApiParameter("prefix", str, description="Folder, or the start of a table name")]

    class OutputSerializer(serializers.Serializer):
        class EntrySerializer(serializers.Serializer):
            name = serializers.CharField()
            path = serializers.CharField()
            kind = serializers.ChoiceField(choices=["directory", "file", "table"])
            size = serializers.IntegerField(allow_null=True)

        entries = EntrySerializer(many=True)

    def get(self, request: Request, project: str, name: str) -> Response:
        found = project_get(slug=project)
        repositories.commit_get(project, branch_of(self.env))
        prefix = request.query_params.get("prefix", "")
        return self.answer(task_run(project=found, environment=self.env, task="browse", connection=name, prefix=prefix))


class ChannelListApi(BaseApi):
    scope = Scope.CONNECTION_READ

    class OutputSerializer(serializers.Serializer):
        class ChannelSerializer(serializers.Serializer):
            name = serializers.CharField()
            kind = serializers.CharField()
            target = serializers.CharField()
            sent_at = serializers.DateTimeField(allow_null=True)
            send_error = serializers.CharField()

        channels = ChannelSerializer(many=True)

    def get(self, request: Request, project: str) -> Response:
        return self.answer({"channels": channel_list(project=project_get(slug=project))})


class ChannelSetApi(BaseApi):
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
        return self.answer(channel_set(project=project_get(slug=project), name=name, **self.read(request)))


class ChannelDeleteApi(BaseApi):
    scope = Scope.CONNECTION_WRITE

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, project: str, name: str) -> Response:
        channel_delete(channel=get_object_or_404(Channel, project__slug=project, name=name))
        return self.answer({"deleted": True})


class ChannelTestApi(BaseApi):
    scope = Scope.CONNECTION_WRITE

    class OutputSerializer(serializers.Serializer):
        name = serializers.CharField()
        kind = serializers.CharField()
        target = serializers.CharField()
        sent_at = serializers.DateTimeField(allow_null=True)
        send_error = serializers.CharField()

    def post(self, request: Request, project: str, name: str) -> Response:
        channel = get_object_or_404(Channel, project__slug=project, name=name)
        text = f"{self.user.label} sent a test message from datenstrecke"
        channel_send(channel=channel, title=f"{project}: test message", text=text, event={"event": "test"})
        return self.answer(channel)
