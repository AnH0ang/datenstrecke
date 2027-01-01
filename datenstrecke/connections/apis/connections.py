from typing import Any

from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.connections.models import Binding
from datenstrecke.connections.selectors import connection_get, connection_list, connection_users
from datenstrecke.connections.services.connections import connection_delete, connection_set, connection_test
from datenstrecke.flows.services.tasks import task_run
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
