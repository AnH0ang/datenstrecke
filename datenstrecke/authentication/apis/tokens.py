from django.utils.translation import gettext_noop as _
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.authentication.models import Token
from datenstrecke.authentication.selectors import token_list
from datenstrecke.authentication.services.tokens import token_create, token_revoke
from datenstrecke.common.utils import get_object
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.selectors.projects import project_get


class TokenListApi(BaseApi):
    """The personal tokens of the caller."""

    class OutputSerializer(serializers.Serializer):
        tokens = inline_serializer(
            many=True,
            fields={
                "id": serializers.UUIDField(),
                "name": serializers.CharField(),
                "prefix": serializers.CharField(),
                "owner": serializers.CharField(source="user.label"),
                "owner_id": serializers.UUIDField(source="user.id"),
                "project": serializers.CharField(source="project.slug"),
                "scopes": serializers.ListField(child=serializers.CharField()),
                "created_at": serializers.DateTimeField(),
                "expires_at": serializers.DateTimeField(),
                "last_used_at": serializers.DateTimeField(allow_null=True),
                "expired": serializers.BooleanField(),
            },
        )

    def get(self, request: Request) -> Response:
        data = self.OutputSerializer({"tokens": token_list(user=request.user)}).data
        return Response(data)


class TokenCreateApi(BaseApi):
    """Create a personal token for one project, with scopes that the caller holds there.

    Only this answer holds the secret. A token cannot create tokens, so this takes a session.
    """

    class InputSerializer(serializers.Serializer):
        name = serializers.CharField(max_length=64)
        scopes = serializers.ListField(child=serializers.CharField(), allow_empty=False)
        days = serializers.IntegerField(min_value=1, max_value=365, default=90)
        project = serializers.CharField()

    class OutputSerializer(serializers.Serializer):
        token = inline_serializer(
            fields={
                "id": serializers.UUIDField(),
                "name": serializers.CharField(),
                "prefix": serializers.CharField(),
                "owner": serializers.CharField(source="user.label"),
                "owner_id": serializers.UUIDField(source="user.id"),
                "project": serializers.CharField(source="project.slug"),
                "scopes": serializers.ListField(child=serializers.CharField()),
                "created_at": serializers.DateTimeField(),
                "expires_at": serializers.DateTimeField(),
                "last_used_at": serializers.DateTimeField(allow_null=True),
                "expired": serializers.BooleanField(),
            }
        )
        secret = serializers.CharField(help_text="Shown once")

    def post(self, request: Request) -> Response:
        if request.auth:
            raise ApplicationError(_("A token cannot create tokens"), code="needs_session")
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        project = project_get(slug=values.pop("project"))
        token, secret = token_create(owner=request.user, project=project, **values)
        data = self.OutputSerializer({"token": token, "secret": secret}).data
        return Response(data)


class TokenRevokeApi(BaseApi):
    """Revoke a personal token of the caller, which stops working at once."""

    class OutputSerializer(serializers.Serializer):
        revoked = serializers.BooleanField()

    def post(self, request: Request, token: str) -> Response:
        token_revoke(token=get_object(Token, id=token, user=request.user))
        data = self.OutputSerializer({"revoked": True}).data
        return Response(data)
