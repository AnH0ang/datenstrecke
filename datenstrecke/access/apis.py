import json

from django.http import StreamingHttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter
from rest_framework import serializers
from rest_framework.request import Request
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
from datenstrecke.api.pagination import Pagination
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.selectors import project_get
from datenstrecke.users.models import User


class RoleListApi(BaseApi):
    """Every role and every scope. Signing in is enough, because roles are no secret."""

    class OutputSerializer(serializers.Serializer):
        class RoleSerializer(serializers.Serializer):
            id = serializers.UUIDField()
            name = serializers.CharField()
            description = serializers.CharField()
            scopes = serializers.ListField(child=serializers.CharField())
            preset = serializers.BooleanField()
            instance = serializers.BooleanField()

        class ScopeSerializer(serializers.Serializer):
            scope = serializers.CharField()
            description = serializers.CharField()
            per_environment = serializers.BooleanField()
            instance_only = serializers.BooleanField()

        roles = RoleSerializer(many=True)
        scopes = ScopeSerializer(many=True)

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
        return self.answer({"roles": role_list(instance=True), "scopes": scopes})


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
        return self.answer(role_set(actor=self.user, **self.read(request)))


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
        return self.answer(role_set(actor=self.user, role=get_object_or_404(Role, id=role), **self.read(request)))


class RoleDeleteApi(BaseApi):
    scope = Scope.ROLE_WRITE

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, role: str) -> Response:
        role_delete(role=get_object_or_404(Role, id=role))
        return self.answer({"deleted": True})


class MemberListApi(BaseApi):
    scope = Scope.MEMBER_READ

    class OutputSerializer(serializers.Serializer):
        class BindingSerializer(serializers.Serializer):
            id = serializers.UUIDField()
            role = serializers.CharField(source="role.name")
            role_id = serializers.UUIDField(source="role.id")
            environments = serializers.CharField()
            kind = serializers.CharField()
            principal_id = serializers.CharField()
            name = serializers.CharField()
            email = serializers.CharField()
            created_at = serializers.DateTimeField()

        class PrincipalSerializer(serializers.Serializer):
            id = serializers.CharField()
            kind = serializers.CharField()
            name = serializers.CharField()
            email = serializers.CharField()

        class RoleSerializer(serializers.Serializer):
            id = serializers.UUIDField()
            name = serializers.CharField()
            description = serializers.CharField()
            scopes = serializers.ListField(child=serializers.CharField())
            preset = serializers.BooleanField()
            instance = serializers.BooleanField()

        bindings = BindingSerializer(many=True)
        principals = PrincipalSerializer(many=True)
        roles = RoleSerializer(many=True)

    def get(self, request: Request, project: str) -> Response:
        found = project_get(slug=project)
        values = {
            "bindings": binding_list(project=found),
            "principals": principal_list(project=found),
            "roles": role_list(),
        }
        return self.answer(values)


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
        values, found = self.read(request), project_get(slug=project)
        role = get_object_or_404(Role, id=values["role"])
        if role.instance:
            raise ApplicationError(f"{role.name} is a role of the instance", code="instance_role")
        who = principal_ensure(kind=values["kind"], principal=values["principal"], project=found)
        binding = binding_set(role=role, project=found, environments=values["environments"], actor=self.user, **who)
        return self.answer(binding)


class MemberDeleteApi(BaseApi):
    scope = Scope.MEMBER_WRITE

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, project: str, binding: str) -> Response:
        found = get_object_or_404(RoleBinding.objects.exclude(role__name="trigger"), id=binding, project__slug=project)
        binding_delete(binding=found)
        return self.answer({"deleted": True})


class InstanceMemberListApi(BaseApi):
    scope = Scope.INSTANCE_ADMIN

    class OutputSerializer(serializers.Serializer):
        class BindingSerializer(serializers.Serializer):
            id = serializers.UUIDField()
            role = serializers.CharField(source="role.name")
            role_id = serializers.UUIDField(source="role.id")
            environments = serializers.CharField()
            kind = serializers.CharField()
            principal_id = serializers.CharField()
            name = serializers.CharField()
            email = serializers.CharField()
            created_at = serializers.DateTimeField()

        class PrincipalSerializer(serializers.Serializer):
            id = serializers.CharField()
            kind = serializers.CharField()
            name = serializers.CharField()
            email = serializers.CharField()

        class RoleSerializer(serializers.Serializer):
            id = serializers.UUIDField()
            name = serializers.CharField()
            description = serializers.CharField()
            scopes = serializers.ListField(child=serializers.CharField())
            preset = serializers.BooleanField()
            instance = serializers.BooleanField()

        bindings = BindingSerializer(many=True)
        principals = PrincipalSerializer(many=True)
        roles = RoleSerializer(many=True)

    def get(self, request: Request) -> Response:
        values = {
            "bindings": binding_list(project=None),
            "principals": principal_list(project=None),
            "roles": role_list(instance=True),
        }
        return self.answer(values)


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
        values = self.read(request)
        who = principal_ensure(kind=values["kind"], principal=values["principal"], project=None)
        role = get_object_or_404(Role, id=values["role"])
        binding = binding_set(role=role, project=None, environments=values["environments"], actor=self.user, **who)
        return self.answer(binding)


class InstanceMemberDeleteApi(BaseApi):
    scope = Scope.INSTANCE_ADMIN

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, binding: str) -> Response:
        binding_delete(binding=get_object_or_404(RoleBinding, id=binding, project=None))
        return self.answer({"deleted": True})


class ScopeListApi(BaseApi):
    """What the caller may do in a project. The Studio disables the rest and names the missing scope."""

    class OutputSerializer(serializers.Serializer):
        prod = serializers.ListField(child=serializers.CharField())
        dev = serializers.ListField(child=serializers.CharField())

    def get(self, request: Request, project: str) -> Response:
        return self.answer(scopes_by_kind(user=self.user, project=project))


class PrincipalScopeListApi(BaseApi):
    scope = Scope.MEMBER_READ

    class OutputSerializer(serializers.Serializer):
        prod = serializers.ListField(child=serializers.CharField())
        dev = serializers.ListField(child=serializers.CharField())

    def get(self, request: Request, project: str, principal: str) -> Response:
        return self.answer(scopes_by_kind(user=get_object_or_404(User, id=principal), project=project))


SEARCH = OpenApiParameter("search", str, description="Part of a principal, an operation or a target")


class AuditListApi(BaseApi):
    scope = Scope.AUDIT_READ
    pagination_class = Pagination
    parameters = [SEARCH]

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
        return self.page(audit_list(project=project, search=request.query_params.get("search", "")))


class InstanceAuditListApi(BaseApi):
    scope = Scope.INSTANCE_ADMIN
    pagination_class = Pagination
    parameters = [SEARCH]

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
        return self.page(audit_list(search=request.query_params.get("search", "")))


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
