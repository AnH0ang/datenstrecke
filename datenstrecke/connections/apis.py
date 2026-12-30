from typing import Any

from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.common.utils import get_object
from datenstrecke.connections.models import Binding, Channel
from datenstrecke.connections.selectors import (
    channel_list,
    connection_get,
    connection_list,
    connection_users,
    shared_connection_get,
    shared_connection_list,
    shared_connection_list_lent,
)
from datenstrecke.connections.services import (
    channel_delete,
    channel_send,
    channel_set,
    connection_delete,
    connection_set,
    connection_test,
    shared_connection_delete,
    shared_connection_set,
    shared_connection_test,
)
from datenstrecke.flows.services import task_run
from datenstrecke.projects.selectors.projects import project_get


class ConnectionListApi(BaseApi):
    """The connections of a project, and the datasets on `main` that use them. Of a secret, only the name is shown."""

    scope = Scope.CONNECTION_READ

    class OutputSerializer(serializers.Serializer):
        connections = inline_serializer(
            many=True,
            fields={
                "name": serializers.CharField(source="connection.name"),
                "description": serializers.CharField(source="connection.description"),
                "bindings": inline_serializer(
                    many=True,
                    source="connection.bindings.all",
                    fields={
                        "kind": serializers.CharField(),
                        "type": serializers.CharField(source="source_type"),
                        "config": serializers.DictField(source="source_config"),
                        "secrets": serializers.ListField(child=serializers.CharField(), source="secret_names"),
                        "shared": serializers.CharField(
                            source="shared_name", help_text="The shared connection that stands in for own settings"
                        ),
                        "refusal": serializers.CharField(help_text="Why that one cannot be used any more"),
                        "tested_at": serializers.DateTimeField(allow_null=True),
                        "test_error": serializers.CharField(),
                    },
                ),
                "used_by": serializers.ListField(child=serializers.CharField(), help_text="Datasets on main"),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        found = project_get(slug=project)
        used = connection_users(project=found)
        connections = [
            {"connection": connection, "used_by": used.get(connection.name, [])}
            for connection in connection_list(project=found)
        ]
        data = self.OutputSerializer({"connections": connections}).data
        return Response(data)


class ConnectionSetApi(BaseApi):
    """Define a connection and its bindings. A secret that is left out keeps its value.

    `{"shared": NAME}` as a binding names a shared connection, in the place of settings and secrets of its own.
    """

    scope = Scope.CONNECTION_WRITE

    class InputSerializer(serializers.Serializer):
        description = serializers.CharField(max_length=200, allow_blank=True, default="")
        prod = serializers.DictField(allow_null=True, required=False)
        dev = serializers.DictField(allow_null=True, required=False)

    class OutputSerializer(serializers.Serializer):
        name = serializers.CharField(source="connection.name")
        description = serializers.CharField(source="connection.description")
        bindings = inline_serializer(
            many=True,
            source="connection.bindings.all",
            fields={
                "kind": serializers.CharField(),
                "type": serializers.CharField(source="source_type"),
                "config": serializers.DictField(source="source_config"),
                "secrets": serializers.ListField(child=serializers.CharField(), source="secret_names"),
                "shared": serializers.CharField(
                    source="shared_name", help_text="The shared connection that stands in for own settings"
                ),
                "refusal": serializers.CharField(help_text="Why that one cannot be used any more"),
                "tested_at": serializers.DateTimeField(allow_null=True),
                "test_error": serializers.CharField(),
            },
        )
        used_by = serializers.ListField(child=serializers.CharField(), help_text="Datasets on main")

    def post(self, request: Request, project: str, name: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        bindings: dict[str, Any] = {kind: values[kind] for kind in ("prod", "dev") if kind in values}
        found = project_get(slug=project)
        connection = connection_set(project=found, name=name, description=values["description"], bindings=bindings)
        used_by = connection_users(project=found).get(name, [])
        data = self.OutputSerializer({"connection": connection, "used_by": used_by}).data
        return Response(data)


class ConnectionDeleteApi(BaseApi):
    """Delete a connection with its bindings and secrets, also when datasets still use it."""

    scope = Scope.CONNECTION_WRITE

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, project: str, name: str) -> Response:
        connection_delete(connection=connection_get(project=project_get(slug=project), name=name))
        data = self.OutputSerializer({"deleted": True}).data
        return Response(data)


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
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        connection = connection_get(project=project_get(slug=project), name=name)
        result = connection_test(connection=connection, **serializer.validated_data)
        data = self.OutputSerializer(result).data
        return Response(data)


class ConnectionBrowseApi(BaseApi):
    """Files and tables of a connection, for the source form."""

    scope = Scope.CONNECTION_USE

    class FilterSerializer(serializers.Serializer):
        prefix = serializers.CharField(default="", allow_blank=True, help_text="Folder, or the start of a table name")

    class OutputSerializer(serializers.Serializer):
        entries = inline_serializer(
            many=True,
            fields={
                "name": serializers.CharField(),
                "path": serializers.CharField(),
                "kind": serializers.ChoiceField(choices=["directory", "file", "table"]),
                "size": serializers.IntegerField(allow_null=True),
            },
        )

    def get(self, request: Request, project: str, name: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        listing = task_run(
            project=project_get(slug=project),
            environment=self.env,
            task="browse",
            connection=name,
            **filters_serializer.validated_data,
        )
        data = self.OutputSerializer(listing).data
        return Response(data)


class LentConnectionListApi(BaseApi):
    """The shared connections that a project may use, which an administrator of the instance keeps."""

    scope = Scope.CONNECTION_READ

    class OutputSerializer(serializers.Serializer):
        connections = inline_serializer(
            many=True,
            fields={
                "name": serializers.CharField(),
                "description": serializers.CharField(),
                "bindings": inline_serializer(
                    many=True,
                    source="bindings.all",
                    fields={
                        "kind": serializers.CharField(),
                        "type": serializers.CharField(),
                        "config": serializers.DictField(source="settings"),
                    },
                ),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        connections = shared_connection_list_lent(project=project_get(slug=project))
        data = self.OutputSerializer({"connections": connections}).data
        return Response(data)


class SharedConnectionListApi(BaseApi):
    """The connections that are kept for several projects, with who may use them and who does."""

    scope = Scope.INSTANCE_ADMIN

    class OutputSerializer(serializers.Serializer):
        connections = inline_serializer(
            many=True,
            fields={
                "name": serializers.CharField(),
                "description": serializers.CharField(),
                "everywhere": serializers.BooleanField(help_text="Every project may use it"),
                "projects": serializers.ListField(child=serializers.CharField(), source="project_names"),
                "bindings": inline_serializer(
                    many=True,
                    source="bindings.all",
                    fields={
                        "kind": serializers.CharField(),
                        "type": serializers.CharField(),
                        "config": serializers.DictField(source="settings"),
                        "secrets": serializers.ListField(child=serializers.CharField(), source="secret_names"),
                        "tested_at": serializers.DateTimeField(allow_null=True),
                        "test_error": serializers.CharField(),
                    },
                ),
                "users": inline_serializer(
                    many=True,
                    fields={
                        "project": serializers.CharField(source="connection.project.slug"),
                        "connection": serializers.CharField(source="connection.name", help_text="Its name there"),
                        "kind": serializers.CharField(),
                        "refusal": serializers.CharField(help_text="Why it does not work there any more"),
                    },
                ),
            },
        )

    def get(self, request: Request) -> Response:
        data = self.OutputSerializer({"connections": shared_connection_list()}).data
        return Response(data)


class SharedConnectionSetApi(BaseApi):
    """Create or change a connection for several projects. A secret that is left out keeps its value.

    What it has for `prod` is only used in `prod`, and what it has for branches only there.
    """

    scope = Scope.INSTANCE_ADMIN

    class InputSerializer(serializers.Serializer):
        description = serializers.CharField(max_length=200, allow_blank=True, default="")
        everywhere = serializers.BooleanField(default=False, help_text="Let every project use it")
        projects = serializers.ListField(
            child=serializers.CharField(), default=list, help_text="The projects that may use it"
        )
        prod = serializers.DictField(allow_null=True, required=False)
        dev = serializers.DictField(allow_null=True, required=False)
        despite_projects = serializers.BooleanField(
            default=False, help_text="Also if a project that uses it loses it. Its builds fail afterwards"
        )

    class OutputSerializer(serializers.Serializer):
        name = serializers.CharField()
        bindings = inline_serializer(
            many=True, source="bindings.all", fields={"kind": serializers.CharField(), "type": serializers.CharField()}
        )

    def post(self, request: Request, name: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        bindings: dict[str, Any] = {kind: values.pop(kind) for kind in ("prod", "dev") if kind in values}
        connection = shared_connection_set(name=name, bindings=bindings, **values)
        data = self.OutputSerializer(connection).data
        return Response(data)


class SharedConnectionDeleteApi(BaseApi):
    """Delete a shared connection with its secrets. A project that uses it has no binding afterwards."""

    scope = Scope.INSTANCE_ADMIN

    class InputSerializer(serializers.Serializer):
        despite_projects = serializers.BooleanField(default=False, help_text="Also if projects use it")

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, name: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        shared_connection_delete(connection=shared_connection_get(name=name), **serializer.validated_data)
        data = self.OutputSerializer({"deleted": True}).data
        return Response(data)


class SharedConnectionTestApi(BaseApi):
    """List the root of a shared connection, from a worker, in the Python environment of a project that may use it."""

    scope = Scope.INSTANCE_ADMIN

    class InputSerializer(serializers.Serializer):
        kind = serializers.ChoiceField(choices=["prod", "dev"])

    class OutputSerializer(serializers.Serializer):
        ok = serializers.BooleanField()
        error = serializers.CharField()
        entries = serializers.IntegerField()

    def post(self, request: Request, name: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        result = shared_connection_test(connection=shared_connection_get(name=name), **serializer.validated_data)
        data = self.OutputSerializer(result).data
        return Response(data)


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
