import json

from django.http import StreamingHttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.models import Role, RoleBinding
from datenstrecke.access.scopes import ENVIRONMENT_SCOPES, INSTANCE_SCOPES, Scope
from datenstrecke.access.selectors import (
    audit_list,
    binding_list,
    principal_list,
    role_list,
    scopes_by_kind,
)
from datenstrecke.access.services import binding_delete, binding_set, principal_ensure, role_delete, role_set
from datenstrecke.api.base import BaseApi
from datenstrecke.api.pagination import Pagination, get_paginated_response
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.users.models import User


class RoleListApi(BaseApi):
    """Every role and every scope. Signing in is enough, because roles are no secret."""

    class OutputSerializer(serializers.Serializer):
        roles = inline_serializer(
            many=True,
            fields={
                "id": serializers.UUIDField(),
                "name": serializers.CharField(),
                "description": serializers.CharField(),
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
        scopes = [
            {
                "scope": scope.value,
                "description": scope.label,
                "per_environment": scope in ENVIRONMENT_SCOPES,
                "instance_only": scope in INSTANCE_SCOPES,
            }
            for scope in Scope
        ]
        data = self.OutputSerializer({"roles": role_list(instance=True), "scopes": scopes}).data
        return Response(data)


class RoleCreateApi(BaseApi):
    scope = Scope.ROLE_WRITE

    class InputSerializer(serializers.Serializer):
        name = serializers.SlugField(max_length=64)
        description = serializers.CharField(max_length=200, allow_blank=True, default="")
        scopes = serializers.ListField(child=serializers.CharField(), allow_empty=False)

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        name = serializers.CharField()
        description = serializers.CharField()
        scopes = serializers.ListField(child=serializers.CharField())
        preset = serializers.BooleanField()
        instance = serializers.BooleanField()

    def post(self, request: Request) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        role = role_set(actor=request.user, **serializer.validated_data)
        data = self.OutputSerializer(role).data
        return Response(data)


class RoleUpdateApi(BaseApi):
    scope = Scope.ROLE_WRITE

    class InputSerializer(serializers.Serializer):
        name = serializers.SlugField(max_length=64)
        description = serializers.CharField(max_length=200, allow_blank=True, default="")
        scopes = serializers.ListField(child=serializers.CharField(), allow_empty=False)

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        name = serializers.CharField()
        description = serializers.CharField()
        scopes = serializers.ListField(child=serializers.CharField())
        preset = serializers.BooleanField()
        instance = serializers.BooleanField()

    def post(self, request: Request, role: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        updated = role_set(actor=request.user, role=get_object_or_404(Role, id=role), **serializer.validated_data)
        data = self.OutputSerializer(updated).data
        return Response(data)


class RoleDeleteApi(BaseApi):
    scope = Scope.ROLE_WRITE

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, role: str) -> Response:
        role_delete(role=get_object_or_404(Role, id=role))
        data = self.OutputSerializer({"deleted": True}).data
        return Response(data)


class MemberListApi(BaseApi):
    scope = Scope.MEMBER_READ

    class OutputSerializer(serializers.Serializer):
        bindings = inline_serializer(
            many=True,
            fields={
                "id": serializers.UUIDField(),
                "role": serializers.CharField(source="role.name"),
                "role_id": serializers.UUIDField(source="role.id"),
                "environments": serializers.CharField(),
                "kind": serializers.CharField(),
                "principal_id": serializers.CharField(),
                "name": serializers.CharField(),
                "email": serializers.CharField(),
                "created_at": serializers.DateTimeField(),
            },
        )
        principals = inline_serializer(
            many=True,
            fields={
                "id": serializers.CharField(),
                "kind": serializers.CharField(),
                "name": serializers.CharField(),
                "email": serializers.CharField(),
            },
        )
        roles = inline_serializer(
            many=True,
            fields={
                "id": serializers.UUIDField(),
                "name": serializers.CharField(),
                "description": serializers.CharField(),
                "scopes": serializers.ListField(child=serializers.CharField()),
                "preset": serializers.BooleanField(),
                "instance": serializers.BooleanField(),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        found = project_get(slug=project)
        values = {
            "bindings": binding_list(project=found),
            "principals": principal_list(project=found),
            "roles": role_list(),
        }
        data = self.OutputSerializer(values).data
        return Response(data)


class MemberCreateApi(BaseApi):
    scope = Scope.MEMBER_WRITE

    class InputSerializer(serializers.Serializer):
        kind = serializers.ChoiceField(choices=["person", "service", "group"])
        principal = serializers.CharField(help_text="An id, or the e-mail address of a person or the name of a group")
        role = serializers.UUIDField()
        environments = serializers.ChoiceField(choices=RoleBinding.Environments.choices, default="all")

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        role = serializers.CharField(source="role.name")
        role_id = serializers.UUIDField(source="role.id")
        environments = serializers.CharField()
        kind = serializers.CharField()
        principal_id = serializers.CharField()
        name = serializers.CharField()
        email = serializers.CharField()
        created_at = serializers.DateTimeField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values, found = serializer.validated_data, project_get(slug=project)
        role = get_object_or_404(Role, id=values["role"])
        if role.instance:
            raise ApplicationError(f"{role.name} is a role of the instance", code="instance_role")
        who = principal_ensure(kind=values["kind"], principal=values["principal"], project=found)
        binding = binding_set(role=role, project=found, environments=values["environments"], actor=request.user, **who)
        data = self.OutputSerializer(binding).data
        return Response(data)


class MemberDeleteApi(BaseApi):
    scope = Scope.MEMBER_WRITE

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, project: str, binding: str) -> Response:
        found = get_object_or_404(RoleBinding.objects.exclude(role__name="trigger"), id=binding, project__slug=project)
        binding_delete(binding=found)
        data = self.OutputSerializer({"deleted": True}).data
        return Response(data)


class InstanceMemberListApi(BaseApi):
    scope = Scope.INSTANCE_ADMIN

    class OutputSerializer(serializers.Serializer):
        bindings = inline_serializer(
            many=True,
            fields={
                "id": serializers.UUIDField(),
                "role": serializers.CharField(source="role.name"),
                "role_id": serializers.UUIDField(source="role.id"),
                "environments": serializers.CharField(),
                "kind": serializers.CharField(),
                "principal_id": serializers.CharField(),
                "name": serializers.CharField(),
                "email": serializers.CharField(),
                "created_at": serializers.DateTimeField(),
            },
        )
        principals = inline_serializer(
            many=True,
            fields={
                "id": serializers.CharField(),
                "kind": serializers.CharField(),
                "name": serializers.CharField(),
                "email": serializers.CharField(),
            },
        )
        roles = inline_serializer(
            many=True,
            fields={
                "id": serializers.UUIDField(),
                "name": serializers.CharField(),
                "description": serializers.CharField(),
                "scopes": serializers.ListField(child=serializers.CharField()),
                "preset": serializers.BooleanField(),
                "instance": serializers.BooleanField(),
            },
        )

    def get(self, request: Request) -> Response:
        values = {
            "bindings": binding_list(project=None),
            "principals": principal_list(project=None),
            "roles": role_list(instance=True),
        }
        data = self.OutputSerializer(values).data
        return Response(data)


class InstanceMemberCreateApi(BaseApi):
    scope = Scope.INSTANCE_ADMIN

    class InputSerializer(serializers.Serializer):
        kind = serializers.ChoiceField(choices=["person", "service", "group"])
        principal = serializers.CharField(help_text="An id, or the e-mail address of a person or the name of a group")
        role = serializers.UUIDField()
        environments = serializers.ChoiceField(choices=RoleBinding.Environments.choices, default="all")

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        role = serializers.CharField(source="role.name")
        role_id = serializers.UUIDField(source="role.id")
        environments = serializers.CharField()
        kind = serializers.CharField()
        principal_id = serializers.CharField()
        name = serializers.CharField()
        email = serializers.CharField()
        created_at = serializers.DateTimeField()

    def post(self, request: Request) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        who = principal_ensure(kind=values["kind"], principal=values["principal"], project=None)
        role = get_object_or_404(Role, id=values["role"])
        binding = binding_set(role=role, project=None, environments=values["environments"], actor=request.user, **who)
        data = self.OutputSerializer(binding).data
        return Response(data)


class InstanceMemberDeleteApi(BaseApi):
    scope = Scope.INSTANCE_ADMIN

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, binding: str) -> Response:
        binding_delete(binding=get_object_or_404(RoleBinding, id=binding, project=None))
        data = self.OutputSerializer({"deleted": True}).data
        return Response(data)


class ScopeListApi(BaseApi):
    """What the caller may do in a project. The Studio disables the rest and names the missing scope."""

    class OutputSerializer(serializers.Serializer):
        prod = serializers.ListField(child=serializers.CharField())
        dev = serializers.ListField(child=serializers.CharField())

    def get(self, request: Request, project: str) -> Response:
        scopes = scopes_by_kind(user=request.user, project=project)
        data = self.OutputSerializer(scopes).data
        return Response(data)


class PrincipalScopeListApi(BaseApi):
    scope = Scope.MEMBER_READ

    class OutputSerializer(serializers.Serializer):
        prod = serializers.ListField(child=serializers.CharField())
        dev = serializers.ListField(child=serializers.CharField())

    def get(self, request: Request, project: str, principal: str) -> Response:
        scopes = scopes_by_kind(user=get_object_or_404(User, id=principal), project=project)
        data = self.OutputSerializer(scopes).data
        return Response(data)


class AuditListApi(BaseApi):
    scope = Scope.AUDIT_READ
    pagination_class = Pagination

    class FilterSerializer(serializers.Serializer):
        search = serializers.CharField(
            default="", allow_blank=True, help_text="Part of a principal, an operation or a target"
        )

    class OutputSerializer(serializers.Serializer):
        id = serializers.IntegerField()
        created_at = serializers.DateTimeField()
        principal = serializers.CharField()
        token = serializers.CharField()
        operation = serializers.CharField()
        scope = serializers.CharField()
        project = serializers.CharField()
        environment = serializers.CharField()
        target = serializers.CharField()
        outcome = serializers.CharField()

    def get(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        return get_paginated_response(
            pagination_class=self.pagination_class,
            serializer_class=self.OutputSerializer,
            queryset=audit_list(project=project, **filters_serializer.validated_data),
            request=request,
            view=self,
        )


class InstanceAuditListApi(BaseApi):
    scope = Scope.INSTANCE_ADMIN
    pagination_class = Pagination

    class FilterSerializer(serializers.Serializer):
        search = serializers.CharField(
            default="", allow_blank=True, help_text="Part of a principal, an operation or a target"
        )

    class OutputSerializer(serializers.Serializer):
        id = serializers.IntegerField()
        created_at = serializers.DateTimeField()
        principal = serializers.CharField()
        token = serializers.CharField()
        operation = serializers.CharField()
        scope = serializers.CharField()
        project = serializers.CharField()
        environment = serializers.CharField()
        target = serializers.CharField()
        outcome = serializers.CharField()

    def get(self, request: Request) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        return get_paginated_response(
            pagination_class=self.pagination_class,
            serializer_class=self.OutputSerializer,
            queryset=audit_list(**filters_serializer.validated_data),
            request=request,
            view=self,
        )


class AuditExportApi(BaseApi):
    """The log of a project as JSON lines."""

    scope = Scope.AUDIT_READ
    audited = True
    responses = {(200, "application/x-ndjson"): OpenApiTypes.STR}

    class OutputSerializer(serializers.Serializer):
        """One line."""

        id = serializers.IntegerField()
        created_at = serializers.DateTimeField()
        principal = serializers.CharField()
        token = serializers.CharField()
        operation = serializers.CharField()
        scope = serializers.CharField()
        project = serializers.CharField()
        environment = serializers.CharField()
        target = serializers.CharField()
        outcome = serializers.CharField()

    def get(self, request: Request, project: str) -> StreamingHttpResponse:
        entries = audit_list(project=project).order_by("id").iterator(chunk_size=500)
        lines = (json.dumps(self.OutputSerializer(entry).data) + "\n" for entry in entries)
        response = StreamingHttpResponse(lines, content_type="application/x-ndjson")
        response["Content-Disposition"] = f'attachment; filename="{project}-audit.jsonl"'
        return response


class GateMlflowApi(BaseApi):
    """Caddy asks before each request to the MLflow UI, which shows the experiments of every project."""

    class OutputSerializer(serializers.Serializer):
        allowed = serializers.BooleanField()

    def scopes_needed(self, request: Request) -> list[Scope]:
        return [Scope.MODEL_READ]

    def get(self, request: Request) -> Response:
        return Response({"allowed": True})


class GateTemporalApi(BaseApi):
    scope = Scope.INSTANCE_ADMIN

    class OutputSerializer(serializers.Serializer):
        allowed = serializers.BooleanField()

    def get(self, request: Request) -> Response:
        return Response({"allowed": True})
