from typing import Any

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.utils.translation import gettext_noop as _
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors import scopes_effective
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.authentication.models import Token
from datenstrecke.authentication.selectors import provider_list, sign_up_open, token_list, token_list_services
from datenstrecke.authentication.services import account_create, token_create, token_revoke
from datenstrecke.common.utils import get_object
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.users.models import User
from datenstrecke.users.selectors import service_account_list
from datenstrecke.users.services import service_account_create, service_account_delete


class SessionGetApi(BaseApi):
    """Who is signed in, and how a person can sign in."""

    public = True

    class OutputSerializer(serializers.Serializer):
        user = inline_serializer(
            allow_null=True,
            fields={
                "id": serializers.UUIDField(),
                "email": serializers.CharField(),
                "name": serializers.CharField(source="label"),
                "groups": serializers.ListField(child=serializers.CharField(), source="group_names"),
            },
        )
        instance_scopes = serializers.ListField(child=serializers.CharField())
        password_sign_in = serializers.BooleanField()
        sign_up = serializers.BooleanField()
        providers = inline_serializer(
            many=True,
            fields={
                "id": serializers.CharField(),
                "name": serializers.CharField(),
                "url": serializers.CharField(help_text="Where a form of the sign-in page posts to"),
            },
        )

    def get(self, request: Request) -> Response:
        user = request.user if isinstance(request.user, User) else None
        data = self.OutputSerializer(
            {
                "user": user,
                "instance_scopes": scopes_effective(user=user, project="", environment="") if user else [],
                "password_sign_in": settings.DATENSTRECKE_PASSWORD_SIGN_IN,
                "sign_up": sign_up_open(),
                "providers": provider_list(),
            }
        ).data
        return Response(data)


class ClientThrottle(SimpleRateThrottle):
    """Attempts to sign in and up from one address. Each process of the API counts for itself."""

    rate = "100/hour"

    def get_cache_key(self, request: Any, view: Any) -> str:
        return f"client:{self.get_ident(request)}"


class SessionCreateApi(BaseApi):
    """Sign in with a password, where the installation allows it."""

    public = True
    throttle_classes = [ClientThrottle]

    class InputSerializer(serializers.Serializer):
        email = serializers.EmailField()
        password = serializers.CharField()

    class OutputSerializer(serializers.Serializer):
        user = inline_serializer(
            fields={
                "id": serializers.UUIDField(),
                "email": serializers.CharField(),
                "name": serializers.CharField(source="label"),
                "groups": serializers.ListField(child=serializers.CharField(), source="group_names"),
            }
        )

    def post(self, request: Request) -> Response:
        if not settings.DATENSTRECKE_PASSWORD_SIGN_IN:
            raise ApplicationError(_("Sign in through the identity provider"), code="password_disabled")
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        user = authenticate(request._request, username=values["email"].lower(), password=values["password"])
        if user is None or user.kind != User.Kind.PERSON:  # type: ignore[attr-defined]
            raise ApplicationError(_("The e-mail address or the password is wrong"), code="wrong_credentials")
        login(request._request, user)
        data = self.OutputSerializer({"user": user}).data
        return Response(data)


class AccountCreateApi(BaseApi):
    """Sign up and in with a password. The account sees no project until somebody gives it a role."""

    public = True
    throttle_classes = [ClientThrottle]

    class InputSerializer(serializers.Serializer):
        name = serializers.CharField(max_length=150)
        email = serializers.EmailField(max_length=150)
        password = serializers.CharField(max_length=128)

    class OutputSerializer(serializers.Serializer):
        user = inline_serializer(
            fields={
                "id": serializers.UUIDField(),
                "email": serializers.CharField(),
                "name": serializers.CharField(source="label"),
                "groups": serializers.ListField(child=serializers.CharField(), source="group_names"),
            }
        )

    def post(self, request: Request) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = account_create(**serializer.validated_data)
        login(request._request, user, backend="django.contrib.auth.backends.ModelBackend")
        data = self.OutputSerializer({"user": user}).data
        return Response(data)


class SessionDeleteApi(BaseApi):
    """Sign out. Other sessions and the tokens of the caller stay valid."""

    class OutputSerializer(serializers.Serializer):
        signed_out = serializers.BooleanField()

    def post(self, request: Request) -> Response:
        logout(request._request)
        data = self.OutputSerializer({"signed_out": True}).data
        return Response(data)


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


class ServiceAccountListApi(BaseApi):
    """The service accounts of a project, and their tokens without the secrets."""

    scope = Scope.MEMBER_READ

    class OutputSerializer(serializers.Serializer):
        accounts = inline_serializer(
            many=True,
            fields={
                "id": serializers.UUIDField(),
                "name": serializers.CharField(source="label"),
                "built_in": serializers.BooleanField(),
                "created_at": serializers.DateTimeField(source="date_joined"),
            },
        )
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

    def get(self, request: Request, project: str) -> Response:
        found = project_get(slug=project)
        accounts = service_account_list(project=found)
        data = self.OutputSerializer({"accounts": accounts, "tokens": token_list_services(project=found)}).data
        return Response(data)


class ServiceAccountCreateApi(BaseApi):
    """Create an account for a machine that works in a project. It can do nothing until it is given a role."""

    scope = Scope.TOKEN_WRITE

    class InputSerializer(serializers.Serializer):
        name = serializers.CharField(max_length=64)

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        name = serializers.CharField(source="label")

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        account = service_account_create(project=project_get(slug=project), **serializer.validated_data)
        data = self.OutputSerializer(account).data
        return Response(data)


class ServiceAccountDeleteApi(BaseApi):
    """Switch a service account off, and delete its tokens and roles. The one that triggers run as has to stay."""

    scope = Scope.TOKEN_WRITE

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, project: str, account: str) -> Response:
        service_account_delete(user=get_object(User, id=account, project__slug=project))
        data = self.OutputSerializer({"deleted": True}).data
        return Response(data)


class ServiceTokenCreateApi(BaseApi):
    """Create a token for a service account, with scopes that the account holds. Only this answer has the secret."""

    scope = Scope.TOKEN_WRITE

    class InputSerializer(serializers.Serializer):
        name = serializers.CharField(max_length=64)
        scopes = serializers.ListField(child=serializers.CharField(), allow_empty=False)
        days = serializers.IntegerField(min_value=1, max_value=365, default=90)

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

    def post(self, request: Request, project: str, account: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = get_object(User, id=account, project__slug=project)
        token, secret = token_create(owner=user, project=project_get(slug=project), **serializer.validated_data)
        data = self.OutputSerializer({"token": token, "secret": secret}).data
        return Response(data)


class ServiceTokenRevokeApi(BaseApi):
    """Revoke a token of a service account, which stops working at once."""

    scope = Scope.TOKEN_WRITE

    class OutputSerializer(serializers.Serializer):
        revoked = serializers.BooleanField()

    def post(self, request: Request, project: str, token: str) -> Response:
        token_revoke(token=get_object(Token, id=token, project__slug=project, user__kind=User.Kind.SERVICE))
        data = self.OutputSerializer({"revoked": True}).data
        return Response(data)
