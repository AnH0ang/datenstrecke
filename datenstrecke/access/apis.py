import json

from django.http import StreamingHttpResponse
from drf_spectacular.types import OpenApiTypes
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.models import Role, RoleBinding
from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors import (
    audit_list,
    binding_list,
    colleague_list,
    principal_list,
    role_list,
    scope_list,
    scopes_by_kind,
)
from datenstrecke.access.services import binding_delete, role_delete, role_set
from datenstrecke.api.base import BaseApi
from datenstrecke.api.pagination import Pagination, get_paginated_response
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.authentication.selectors import invitations_open
from datenstrecke.authentication.services.invitations import member_add, member_invite
from datenstrecke.common.utils import get_object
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


class MemberListApi(BaseApi):
    """The roles that were given in a project, who can be picked for one, and the roles to choose from."""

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
                "pending": serializers.BooleanField(help_text="A person who has never signed in"),
                "created_at": serializers.DateTimeField(),
            },
        )
        invitations = serializers.BooleanField(help_text="Whether somebody who never signed in can be invited again")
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
                "description": serializers.CharField(source="about"),
                "scopes": serializers.ListField(child=serializers.CharField()),
                "preset": serializers.BooleanField(),
                "instance": serializers.BooleanField(),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        found = project_get(slug=project)
        values = {
            "bindings": binding_list(project=found),
            "invitations": invitations_open(),
            "principals": principal_list(project=found, user=request.user, token=request.auth),
            "roles": role_list(),
        }
        data = self.OutputSerializer(values).data
        return Response(data)


class ColleagueListApi(BaseApi):
    """The people of a project, also the ones with a role through a group, to ask one of them for something."""

    scope = Scope.MEMBER_READ

    class OutputSerializer(serializers.Serializer):
        people = inline_serializer(
            many=True,
            fields={
                "id": serializers.UUIDField(source="user.id"),
                "name": serializers.CharField(source="user.label"),
                "email": serializers.CharField(source="user.email"),
                "can_publish": serializers.BooleanField(help_text="So they can review a branch"),
                "can_see_runs": serializers.BooleanField(help_text="In `prod`, so a failed run can be theirs"),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        people = colleague_list(project=project_get(slug=project), user=request.user, token=request.auth)
        data = self.OutputSerializer({"people": people}).data
        return Response(data)


class MemberCreateApi(BaseApi):
    """Give a person, a group or a service account a role in a project. The caller has to hold all of its scopes."""

    scope = Scope.MEMBER_WRITE

    class InputSerializer(serializers.Serializer):
        kind = serializers.ChoiceField(choices=["person", "service", "group"])
        principal = serializers.CharField(help_text="An id, or the e-mail address of a person or the name of a group")
        role = serializers.UUIDField()
        environments = serializers.ChoiceField(choices=RoleBinding.Environments.choices, default="all")

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField(source="binding.id")
        role = serializers.CharField(source="binding.role.name")
        role_id = serializers.UUIDField(source="binding.role.id")
        environments = serializers.CharField(source="binding.environments")
        kind = serializers.CharField(source="binding.kind")
        principal_id = serializers.CharField(source="binding.principal_id")
        name = serializers.CharField(source="binding.name")
        email = serializers.CharField(source="binding.email")
        pending = serializers.BooleanField(source="binding.pending", help_text="A person who has never signed in")
        created_at = serializers.DateTimeField(source="binding.created_at")
        mail = serializers.ChoiceField(
            choices=["none", "sent", "failed"], help_text="Whether an e-mail told the person"
        )
        link = serializers.CharField(help_text="An invitation that no e-mail took along, for an instance:admin, once")
        stuck = serializers.BooleanField(help_text="Whether an administrator of the instance has to invite the person")

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        role, found = get_object(Role, id=values.pop("role")), project_get(slug=project)
        self.audit_target = f"{values['principal']} as {role.name}"
        welcome = member_add(project=found, role=role, actor=request.user, token=request.auth, **values)
        self.audit_target = welcome.summary
        data = self.OutputSerializer(welcome).data
        return Response(data)


class MemberInviteApi(BaseApi):
    """Invite a member who has never signed in once more. A link from before stops working."""

    scope = Scope.MEMBER_WRITE

    class OutputSerializer(serializers.Serializer):
        mail = serializers.ChoiceField(
            choices=["none", "sent", "failed"], help_text="Whether an e-mail told the person"
        )
        link = serializers.CharField(help_text="An invitation that no e-mail took along, for an instance:admin, once")
        stuck = serializers.BooleanField(help_text="Whether an administrator of the instance has to invite the person")

    def post(self, request: Request, project: str, binding: str) -> Response:
        found = get_object(RoleBinding, id=binding, project__slug=project)
        welcome = member_invite(binding=found, actor=request.user, token=request.auth)
        self.audit_target = welcome.summary
        data = self.OutputSerializer(welcome).data
        return Response(data)


class MemberDeleteApi(BaseApi):
    """Take away a role that was given in a project. The account or the group stays."""

    scope = Scope.MEMBER_WRITE

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, project: str, binding: str) -> Response:
        found = get_object(RoleBinding.objects.exclude(role__name="trigger"), id=binding, project__slug=project)
        binding_delete(binding=found)
        data = self.OutputSerializer({"deleted": True}).data
        return Response(data)


class InstanceMemberListApi(BaseApi):
    """The roles that were given on the instance, everybody who could get one, and the roles to choose from."""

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
                "pending": serializers.BooleanField(help_text="A person who has never signed in"),
                "created_at": serializers.DateTimeField(),
            },
        )
        invitations = serializers.BooleanField(help_text="Whether somebody who never signed in can be invited again")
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
                "description": serializers.CharField(source="about"),
                "scopes": serializers.ListField(child=serializers.CharField()),
                "preset": serializers.BooleanField(),
                "instance": serializers.BooleanField(),
            },
        )

    def get(self, request: Request) -> Response:
        values = {
            "bindings": binding_list(project=None),
            "invitations": invitations_open(),
            "principals": principal_list(project=None, user=request.user, token=request.auth),
            "roles": role_list(level="instance"),
        }
        data = self.OutputSerializer(values).data
        return Response(data)


class InstanceMemberCreateApi(BaseApi):
    """Give a person or a group a role on the instance, where it counts in every project."""

    scope = Scope.INSTANCE_ADMIN

    class InputSerializer(serializers.Serializer):
        kind = serializers.ChoiceField(choices=["person", "service", "group"])
        principal = serializers.CharField(help_text="An id, or the e-mail address of a person or the name of a group")
        role = serializers.UUIDField()
        environments = serializers.ChoiceField(choices=RoleBinding.Environments.choices, default="all")

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField(source="binding.id")
        role = serializers.CharField(source="binding.role.name")
        role_id = serializers.UUIDField(source="binding.role.id")
        environments = serializers.CharField(source="binding.environments")
        kind = serializers.CharField(source="binding.kind")
        principal_id = serializers.CharField(source="binding.principal_id")
        name = serializers.CharField(source="binding.name")
        email = serializers.CharField(source="binding.email")
        pending = serializers.BooleanField(source="binding.pending", help_text="A person who has never signed in")
        created_at = serializers.DateTimeField(source="binding.created_at")
        mail = serializers.ChoiceField(
            choices=["none", "sent", "failed"], help_text="Whether an e-mail told the person"
        )
        link = serializers.CharField(help_text="An invitation that no e-mail took along, for an instance:admin, once")
        stuck = serializers.BooleanField(help_text="Whether an administrator of the instance has to invite the person")

    def post(self, request: Request) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        role = get_object(Role, id=values.pop("role"))
        self.audit_target = f"{values['principal']} as {role.name}"
        welcome = member_add(project=None, role=role, actor=request.user, token=request.auth, **values)
        self.audit_target = welcome.summary
        data = self.OutputSerializer(welcome).data
        return Response(data)


class InstanceMemberInviteApi(BaseApi):
    """Invite somebody with a role on the instance, who has never signed in, once more."""

    scope = Scope.INSTANCE_ADMIN

    class OutputSerializer(serializers.Serializer):
        mail = serializers.ChoiceField(
            choices=["none", "sent", "failed"], help_text="Whether an e-mail told the person"
        )
        link = serializers.CharField(help_text="An invitation that no e-mail took along, for an instance:admin, once")
        stuck = serializers.BooleanField(help_text="Whether an administrator of the instance has to invite the person")

    def post(self, request: Request, binding: str) -> Response:
        found = get_object(RoleBinding, id=binding, project=None, organization=None)
        welcome = member_invite(binding=found, actor=request.user, token=request.auth)
        self.audit_target = welcome.summary
        data = self.OutputSerializer(welcome).data
        return Response(data)


class InstanceMemberDeleteApi(BaseApi):
    """Take away a role that was given on the instance, unless no administrator would be left."""

    scope = Scope.INSTANCE_ADMIN

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, binding: str) -> Response:
        binding_delete(binding=get_object(RoleBinding, id=binding, project=None, organization=None))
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
    """What a person or a service account may do in a project: in `prod`, and in the environment of a branch."""

    scope = Scope.MEMBER_READ

    class OutputSerializer(serializers.Serializer):
        prod = serializers.ListField(child=serializers.CharField())
        dev = serializers.ListField(child=serializers.CharField())

    def get(self, request: Request, project: str, principal: str) -> Response:
        scopes = scopes_by_kind(user=get_object(User, id=principal), project=project)
        data = self.OutputSerializer(scopes).data
        return Response(data)


class AuditListApi(BaseApi):
    """The audit log of a project, newest entry first. It also holds what was refused or has failed."""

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
            queryset=audit_list(project=project, filters=filters_serializer.validated_data),
            request=request,
            view=self,
        )


class InstanceAuditListApi(BaseApi):
    """The audit log of the instance and of every project, newest entry first."""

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
            queryset=audit_list(filters=filters_serializer.validated_data),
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
        data = self.OutputSerializer({"allowed": True}).data
        return Response(data)


class GateTemporalApi(BaseApi):
    """Caddy asks before each request to the Temporal UI, which shows the workflows of every project."""

    scope = Scope.INSTANCE_ADMIN

    class OutputSerializer(serializers.Serializer):
        allowed = serializers.BooleanField()

    def get(self, request: Request) -> Response:
        data = self.OutputSerializer({"allowed": True}).data
        return Response(data)
