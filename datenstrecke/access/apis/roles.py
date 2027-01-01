from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.models import Role
from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.roles import role_list
from datenstrecke.access.selectors.scopes import scope_list
from datenstrecke.access.services.roles import role_delete, role_set
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.common.utils import get_object


class RoleListApi(BaseApi):
    """Every role and every scope. Signing in is enough, because roles are no secret."""

    class OutputSerializer(serializers.Serializer):
        roles = inline_serializer(
            many=True,
            fields={
                "id": serializers.UUIDField(),
                "name": serializers.CharField(),
                "description": serializers.CharField(source="about"),
                "scopes": serializers.ListField(child=serializers.CharField()),
                "preset": serializers.BooleanField(),
                "instance": serializers.BooleanField(),
            },
        )
        scopes = inline_serializer(
            many=True,
            fields={
                "scope": serializers.CharField(),
                "description": serializers.CharField(),
                "per_environment": serializers.BooleanField(),
                "instance_only": serializers.BooleanField(),
            },
        )

    def get(self, request: Request) -> Response:
        data = self.OutputSerializer({"roles": role_list(level="instance"), "scopes": scope_list()}).data
        return Response(data)


class RoleCreateApi(BaseApi):
    """Define a role as a set of scopes. The caller has to hold each of them on the instance."""

    scope = Scope.ROLE_WRITE

    class InputSerializer(serializers.Serializer):
        name = serializers.SlugField(max_length=64)
        description = serializers.CharField(max_length=200, allow_blank=True, default="")
        scopes = serializers.ListField(child=serializers.CharField(), allow_empty=False)

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        name = serializers.CharField()
        description = serializers.CharField(source="about")
        scopes = serializers.ListField(child=serializers.CharField())
        preset = serializers.BooleanField()
        instance = serializers.BooleanField()

    def post(self, request: Request) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        role = role_set(actor=request.user, token=request.auth, **serializer.validated_data)
        data = self.OutputSerializer(role).data
        return Response(data)


class RoleUpdateApi(BaseApi):
    """Replace the name, description and scopes of a role for everybody who has it. Preset roles cannot be edited."""

    scope = Scope.ROLE_WRITE

    class InputSerializer(serializers.Serializer):
        name = serializers.SlugField(max_length=64)
        description = serializers.CharField(max_length=200, allow_blank=True, default="")
        scopes = serializers.ListField(child=serializers.CharField(), allow_empty=False)

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        name = serializers.CharField()
        description = serializers.CharField(source="about")
        scopes = serializers.ListField(child=serializers.CharField())
        preset = serializers.BooleanField()
        instance = serializers.BooleanField()

    def post(self, request: Request, role: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        found = get_object(Role, id=role)
        updated = role_set(actor=request.user, token=request.auth, role=found, **serializer.validated_data)
        data = self.OutputSerializer(updated).data
        return Response(data)


class RoleDeleteApi(BaseApi):
    """Delete a role that nobody has any more. Preset roles cannot be deleted."""

    scope = Scope.ROLE_WRITE

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, role: str) -> Response:
        role_delete(role=get_object(Role, id=role))
        data = self.OutputSerializer({"deleted": True}).data
        return Response(data)
