from typing import Any

from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.connections.selectors import (
    shared_connection_get,
    shared_connection_list,
    shared_connection_list_lent,
)
from datenstrecke.connections.services.shared_connections import (
    shared_connection_delete,
    shared_connection_set,
    shared_connection_test,
)
from datenstrecke.projects.selectors.projects import project_get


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
