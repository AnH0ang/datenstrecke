import json
from typing import Any

from django.contrib.auth.models import Group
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
    role_is_instance,
    role_list,
    scopes_effective,
)
from datenstrecke.access.services import binding_delete, binding_set, role_delete, role_set
from datenstrecke.api.base import Api
from datenstrecke.api.pagination import Pagination
from datenstrecke.authentication.services import provider_name
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.models import Project
from datenstrecke.projects.selectors import project_get
from datenstrecke.users.models import User
from datenstrecke.users.selectors import service_account_list, user_list
from datenstrecke.users.services import user_create


class RoleSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    description = serializers.CharField()
    scopes = serializers.ListField(child=serializers.CharField())
    preset = serializers.BooleanField()
    instance = serializers.SerializerMethodField()

    def get_instance(self, role: Role) -> bool:
        return role_is_instance(role)


class ScopeSerializer(serializers.Serializer):
    scope = serializers.CharField()
    description = serializers.CharField()
    per_environment = serializers.BooleanField()
    instance_only = serializers.BooleanField()


class RoleListApi(Api):
    """Every role and every scope. Any role is enough, because roles are no secret among members."""

    needs_role = True

    class OutputSerializer(serializers.Serializer):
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


class RoleInput(serializers.Serializer):
    name = serializers.SlugField(max_length=64)
    description = serializers.CharField(max_length=200, allow_blank=True, default="")
    scopes = serializers.ListField(child=serializers.CharField(), allow_empty=False)


class RoleCreateApi(Api):
    scope = Scope.ROLE_WRITE

    class InputSerializer(RoleInput):
        pass

    class OutputSerializer(RoleSerializer):
        pass

    def post(self, request: Request) -> Response:
        return self.answer(role_set(actor=self.user, **self.read(request)))


class RoleUpdateApi(Api):
    scope = Scope.ROLE_WRITE

    class InputSerializer(RoleInput):
        pass

    class OutputSerializer(RoleSerializer):
        pass

    def post(self, request: Request, role: str) -> Response:
        return self.answer(role_set(actor=self.user, role=get_object_or_404(Role, id=role), **self.read(request)))


class RoleDeleteApi(Api):
    scope = Scope.ROLE_WRITE

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, role: str) -> Response:
        role_delete(role=get_object_or_404(Role, id=role))
        return self.answer({"deleted": True})


class BindingSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    role = serializers.CharField(source="role.name")
    role_id = serializers.UUIDField(source="role.id")
    environments = serializers.CharField()
    kind = serializers.SerializerMethodField()
    principal_id = serializers.SerializerMethodField()
    name = serializers.SerializerMethodField()
    email = serializers.SerializerMethodField()
    created_at = serializers.DateTimeField()

    def get_kind(self, binding: RoleBinding) -> str:
        return binding.user.kind if binding.user else "group"

    def get_principal_id(self, binding: RoleBinding) -> str:
        return str(binding.user_id or binding.group_id)

    def get_name(self, binding: RoleBinding) -> str:
        return binding.user.label if binding.user else binding.group.name if binding.group else ""

    def get_email(self, binding: RoleBinding) -> str:
        return binding.user.email if binding.user else ""


class PrincipalSerializer(serializers.Serializer):
    id = serializers.CharField()
    kind = serializers.CharField()
    name = serializers.CharField()
    email = serializers.CharField()


class MemberOutput(serializers.Serializer):
    bindings = BindingSerializer(many=True)
    principals = PrincipalSerializer(many=True)
    roles = RoleSerializer(many=True)


class MemberInput(serializers.Serializer):
    kind = serializers.ChoiceField(choices=["person", "service", "group"])
    principal = serializers.CharField(help_text="An id, or the e-mail address of a person or the name of a group")
    role = serializers.UUIDField()
    environments = serializers.ChoiceField(choices=RoleBinding.Environments.choices, default="all")


def principals_of(project: Project | None) -> list[dict[str, str]]:
    people = [{"id": str(user.id), "kind": "person", "name": user.label, "email": user.email} for user in user_list()]
    groups = [{"id": str(group.id), "kind": "group", "name": group.name, "email": ""} for group in Group.objects.all()]
    services = service_account_list(project=project) if project else []
    return [
        *people,
        *groups,
        *({"id": str(user.id), "kind": "service", "name": user.label, "email": ""} for user in services),
    ]


def principal_find(kind: str, principal: str, project: Project | None) -> dict[str, Any]:
    """An existing principal, or a person or group that has not signed in yet."""
    if kind == "group":
        if principal.isdigit():
            return {"group": get_object_or_404(Group, id=principal)}
        return {"group": Group.objects.get_or_create(name=principal)[0]}
    if "@" in principal:
        found = User.objects.filter(email=principal.lower(), kind=User.Kind.PERSON).first()
        if found is None and provider_name() is None:
            # Without a provider nobody could ever open this account, and the address could not sign up any more.
            raise ApplicationError(f"{principal} has no account. Ask them to sign up first", code="unknown_person")
        return {"user": found or user_create(email=principal)}
    owner = {"project": project} if kind == "service" else {}
    return {"user": get_object_or_404(User, id=principal, kind=kind, **owner)}


class MemberListApi(Api):
    scope = Scope.MEMBER_READ

    class OutputSerializer(MemberOutput):
        pass

    def get(self, request: Request, project: str) -> Response:
        found = project_get(slug=project)
        values = {
            "bindings": binding_list(project=found),
            "principals": principals_of(found),
            "roles": role_list(),
        }
        return self.answer(values)


class MemberCreateApi(Api):
    scope = Scope.MEMBER_WRITE

    class InputSerializer(MemberInput):
        pass

    class OutputSerializer(BindingSerializer):
        pass

    def post(self, request: Request, project: str) -> Response:
        values, found = self.read(request), project_get(slug=project)
        role = get_object_or_404(Role, id=values["role"])
        if role_is_instance(role):
            raise ApplicationError(f"{role.name} is a role of the instance", code="instance_role")
        who = principal_find(values["kind"], values["principal"], found)
        binding = binding_set(role=role, project=found, environments=values["environments"], actor=self.user, **who)
        return self.answer(binding)


class MemberDeleteApi(Api):
    scope = Scope.MEMBER_WRITE

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, project: str, binding: str) -> Response:
        found = get_object_or_404(RoleBinding.objects.exclude(role__name="trigger"), id=binding, project__slug=project)
        binding_delete(binding=found)
        return self.answer({"deleted": True})


class InstanceMemberListApi(Api):
    scope = Scope.INSTANCE_ADMIN

    class OutputSerializer(MemberOutput):
        pass

    def get(self, request: Request) -> Response:
        values = {
            "bindings": binding_list(project=None),
            "principals": principals_of(None),
            "roles": role_list(instance=True),
        }
        return self.answer(values)


class InstanceMemberCreateApi(Api):
    scope = Scope.INSTANCE_ADMIN

    class InputSerializer(MemberInput):
        pass

    class OutputSerializer(BindingSerializer):
        pass

    def post(self, request: Request) -> Response:
        values = self.read(request)
        who = principal_find(values["kind"], values["principal"], None)
        role = get_object_or_404(Role, id=values["role"])
        binding = binding_set(role=role, project=None, environments=values["environments"], actor=self.user, **who)
        return self.answer(binding)


class InstanceMemberDeleteApi(Api):
    scope = Scope.INSTANCE_ADMIN

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, binding: str) -> Response:
        binding_delete(binding=get_object_or_404(RoleBinding, id=binding, project=None))
        return self.answer({"deleted": True})


class ScopeOutput(serializers.Serializer):
    prod = serializers.ListField(child=serializers.CharField())
    dev = serializers.ListField(child=serializers.CharField())


class ScopeListApi(Api):
    """What the caller may do in a project. The Studio disables the rest and names the missing scope."""

    class OutputSerializer(ScopeOutput):
        pass

    def get(self, request: Request, project: str) -> Response:
        return self.answer(scopes_both(self.user, project))


class PrincipalScopeListApi(Api):
    scope = Scope.MEMBER_READ

    class OutputSerializer(ScopeOutput):
        pass

    def get(self, request: Request, project: str, principal: str) -> Response:
        return self.answer(scopes_both(get_object_or_404(User, id=principal), project))


def scopes_both(user: User, project: str) -> dict[str, list[str]]:
    return {
        "prod": scopes_effective(user=user, project=project, environment="prod"),
        "dev": scopes_effective(user=user, project=project, environment="dev"),
    }


class AuditSerializer(serializers.Serializer):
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


SEARCH = OpenApiParameter("search", str, description="Part of a principal, an operation or a target")


class AuditListApi(Api):
    scope = Scope.AUDIT_READ
    pagination_class = Pagination
    parameters = [SEARCH]

    class OutputSerializer(AuditSerializer):
        pass

    def get(self, request: Request, project: str) -> Response:
        return self.page(audit_list(project=project, search=request.query_params.get("search", "")))


class InstanceAuditListApi(Api):
    scope = Scope.INSTANCE_ADMIN
    pagination_class = Pagination
    parameters = [SEARCH]

    class OutputSerializer(AuditSerializer):
        pass

    def get(self, request: Request) -> Response:
        return self.page(audit_list(search=request.query_params.get("search", "")))


class AuditExportApi(Api):
    """The log of a project as JSON lines."""

    scope = Scope.AUDIT_READ
    audited = True
    OutputSerializer = {(200, "application/x-ndjson"): OpenApiTypes.STR}

    def get(self, request: Request, project: str) -> StreamingHttpResponse:
        entries = audit_list(project=project).order_by("id").iterator(chunk_size=500)
        lines = (json.dumps(AuditSerializer(entry).data) + "\n" for entry in entries)
        response = StreamingHttpResponse(lines, content_type="application/x-ndjson")
        response["Content-Disposition"] = f'attachment; filename="{project}-audit.jsonl"'
        return response


class GateOutput(serializers.Serializer):
    allowed = serializers.BooleanField()


class GateMlflowApi(Api):
    """Caddy asks before each request to the MLflow UI, which shows the experiments of every project."""

    OutputSerializer = GateOutput

    def scopes_needed(self, request: Request) -> list[Scope]:
        return [Scope.MODEL_READ]

    def get(self, request: Request) -> Response:
        return Response({"allowed": True})


class GateTemporalApi(Api):
    scope = Scope.INSTANCE_ADMIN
    OutputSerializer = GateOutput

    def get(self, request: Request) -> Response:
        return Response({"allowed": True})
