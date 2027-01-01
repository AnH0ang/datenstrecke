from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.models import Role, RoleBinding
from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.bindings import binding_list
from datenstrecke.access.selectors.colleagues import colleague_list
from datenstrecke.access.selectors.principals import principal_list
from datenstrecke.access.selectors.roles import role_list
from datenstrecke.access.services.bindings import binding_delete
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.authentication.selectors import invitations_open
from datenstrecke.authentication.services.invitations import member_add, member_invite
from datenstrecke.common.utils import get_object
from datenstrecke.projects.selectors.projects import project_get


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
