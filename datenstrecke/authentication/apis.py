from typing import Any

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.password_validation import validate_password
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors import scopes_effective
from datenstrecke.api.base import BaseApi
from datenstrecke.authentication.models import Token
from datenstrecke.authentication.selectors import sign_up_open, token_list, token_list_services
from datenstrecke.authentication.services import token_create, token_revoke
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.projects.selectors import project_get
from datenstrecke.users.models import User
from datenstrecke.users.selectors import service_account_list
from datenstrecke.users.services import service_account_create, service_account_delete, user_create


class SessionGetApi(BaseApi):
    """Who is signed in, and how a person can sign in."""

    public = True

    class OutputSerializer(serializers.Serializer):
        class UserSerializer(serializers.Serializer):
            id = serializers.UUIDField()
            email = serializers.CharField()
            name = serializers.CharField(source="label")
            groups = serializers.ListField(child=serializers.CharField(), source="group_names")

        user = UserSerializer(allow_null=True)
        instance_scopes = serializers.ListField(child=serializers.CharField())
        password_sign_in = serializers.BooleanField()
        sign_up = serializers.BooleanField()
        provider = serializers.CharField(allow_null=True)

    def get(self, request: Request) -> Response:
        get_token(request._request)
        user = request.user if isinstance(request.user, User) else None
        apps = settings.SOCIALACCOUNT_PROVIDERS["openid_connect"]["APPS"]
        return self.answer(
            {
                "user": user,
                "instance_scopes": scopes_effective(user=user, project="", environment="") if user else [],
                "password_sign_in": settings.DATENSTRECKE_PASSWORD_SIGN_IN,
                "sign_up": sign_up_open(),
                "provider": apps[0]["name"] if apps else None,
            }
        )


class ClientThrottle(SimpleRateThrottle):
    """Attempts to sign in and up from one address. Each process of the API counts for itself."""

    rate = "100/hour"

    def get_cache_key(self, request: Request, view: Any) -> str:
        return f"client:{self.get_ident(request)}"


class SessionCreateApi(BaseApi):
    """Sign in with a password, where the installation allows it."""

    public = True
    throttle_classes = [ClientThrottle]

    class InputSerializer(serializers.Serializer):
        email = serializers.EmailField()
        password = serializers.CharField()

    class OutputSerializer(serializers.Serializer):
        class UserSerializer(serializers.Serializer):
            id = serializers.UUIDField()
            email = serializers.CharField()
            name = serializers.CharField(source="label")
            groups = serializers.ListField(child=serializers.CharField(), source="group_names")

        user = UserSerializer()

    def post(self, request: Request) -> Response:
        if not settings.DATENSTRECKE_PASSWORD_SIGN_IN:
            raise ApplicationError("Sign in through the identity provider", code="password_disabled")
        values = self.read(request)
        user = authenticate(request._request, username=values["email"].lower(), password=values["password"])
        if user is None or user.kind != User.Kind.PERSON:  # type: ignore[attr-defined]
            raise ApplicationError("The e-mail address or the password is wrong", code="wrong_credentials")
        login(request._request, user)
        return self.answer({"user": user})


class AccountCreateApi(BaseApi):
    """Sign up and in with a password. The account sees no project until somebody gives it a role."""

    public = True
    throttle_classes = [ClientThrottle]

    class InputSerializer(serializers.Serializer):
        name = serializers.CharField(max_length=150)
        email = serializers.EmailField(max_length=150)
        password = serializers.CharField(max_length=128)

    class OutputSerializer(serializers.Serializer):
        class UserSerializer(serializers.Serializer):
            id = serializers.UUIDField()
            email = serializers.CharField()
            name = serializers.CharField(source="label")
            groups = serializers.ListField(child=serializers.CharField(), source="group_names")

        user = UserSerializer()

    def post(self, request: Request) -> Response:
        if not sign_up_open():
            raise ApplicationError("Accounts come from the identity provider", code="sign_up_closed")
        values = self.read(request)
        validate_password(values["password"])
        user = user_create(**values)
        login(request._request, user, backend="django.contrib.auth.backends.ModelBackend")
        return self.answer({"user": user})


class SessionDeleteApi(BaseApi):
    class OutputSerializer(serializers.Serializer):
        signed_out = serializers.BooleanField()

    def post(self, request: Request) -> Response:
        logout(request._request)
        return self.answer({"signed_out": True})


class TokenListApi(BaseApi):
    """The personal tokens of the caller."""

    class OutputSerializer(serializers.Serializer):
        class TokenSerializer(serializers.Serializer):
            id = serializers.UUIDField()
            name = serializers.CharField()
            prefix = serializers.CharField()
            owner = serializers.CharField(source="user.label")
            owner_id = serializers.UUIDField(source="user.id")
            project = serializers.CharField(source="project.slug")
            scopes = serializers.ListField(child=serializers.CharField())
            created_at = serializers.DateTimeField()
            expires_at = serializers.DateTimeField()
            last_used_at = serializers.DateTimeField(allow_null=True)
            expired = serializers.BooleanField()

        tokens = TokenSerializer(many=True)

    def get(self, request: Request) -> Response:
        return self.answer({"tokens": token_list(user=self.user)})


class TokenCreateApi(BaseApi):
    class InputSerializer(serializers.Serializer):
        name = serializers.CharField(max_length=64)
        scopes = serializers.ListField(child=serializers.CharField(), allow_empty=False)
        days = serializers.IntegerField(min_value=1, max_value=365, default=90)
        project = serializers.CharField()

    class OutputSerializer(serializers.Serializer):
        class TokenSerializer(serializers.Serializer):
            id = serializers.UUIDField()
            name = serializers.CharField()
            prefix = serializers.CharField()
            owner = serializers.CharField(source="user.label")
            owner_id = serializers.UUIDField(source="user.id")
            project = serializers.CharField(source="project.slug")
            scopes = serializers.ListField(child=serializers.CharField())
            created_at = serializers.DateTimeField()
            expires_at = serializers.DateTimeField()
            last_used_at = serializers.DateTimeField(allow_null=True)
            expired = serializers.BooleanField()

        token = TokenSerializer()
        secret = serializers.CharField(help_text="Shown once")

    def post(self, request: Request) -> Response:
        if request.auth:
            raise ApplicationError("A token cannot create tokens", code="needs_session")
        values = self.read(request)
        project = project_get(slug=values.pop("project"))
        token, secret = token_create(owner=self.user, project=project, **values)
        return self.answer({"token": token, "secret": secret})


class TokenRevokeApi(BaseApi):
    class OutputSerializer(serializers.Serializer):
        revoked = serializers.BooleanField()

    def post(self, request: Request, token: str) -> Response:
        token_revoke(token=get_object_or_404(Token, id=token, user=self.user))
        return self.answer({"revoked": True})


class ServiceAccountListApi(BaseApi):
    scope = Scope.MEMBER_READ

    class OutputSerializer(serializers.Serializer):
        class TokenSerializer(serializers.Serializer):
            id = serializers.UUIDField()
            name = serializers.CharField()
            prefix = serializers.CharField()
            owner = serializers.CharField(source="user.label")
            owner_id = serializers.UUIDField(source="user.id")
            project = serializers.CharField(source="project.slug")
            scopes = serializers.ListField(child=serializers.CharField())
            created_at = serializers.DateTimeField()
            expires_at = serializers.DateTimeField()
            last_used_at = serializers.DateTimeField(allow_null=True)
            expired = serializers.BooleanField()

        class AccountSerializer(serializers.Serializer):
            id = serializers.UUIDField()
            name = serializers.CharField(source="label")
            built_in = serializers.BooleanField()
            created_at = serializers.DateTimeField(source="date_joined")

        accounts = AccountSerializer(many=True)
        tokens = TokenSerializer(many=True)

    def get(self, request: Request, project: str) -> Response:
        found = project_get(slug=project)
        accounts = service_account_list(project=found)
        return self.answer({"accounts": accounts, "tokens": token_list_services(project=found)})


class ServiceAccountCreateApi(BaseApi):
    scope = Scope.TOKEN_WRITE

    class InputSerializer(serializers.Serializer):
        name = serializers.CharField(max_length=64)

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        name = serializers.CharField(source="label")

    def post(self, request: Request, project: str) -> Response:
        return self.answer(service_account_create(project=project_get(slug=project), **self.read(request)))


class ServiceAccountDeleteApi(BaseApi):
    scope = Scope.TOKEN_WRITE

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, project: str, account: str) -> Response:
        user = get_object_or_404(User, id=account, project__slug=project)
        if user.built_in:
            raise ApplicationError("Triggers need this account", code="built_in_account")
        service_account_delete(user=user)
        return self.answer({"deleted": True})


class ServiceTokenCreateApi(BaseApi):
    scope = Scope.TOKEN_WRITE

    class InputSerializer(serializers.Serializer):
        name = serializers.CharField(max_length=64)
        scopes = serializers.ListField(child=serializers.CharField(), allow_empty=False)
        days = serializers.IntegerField(min_value=1, max_value=365, default=90)

    class OutputSerializer(serializers.Serializer):
        class TokenSerializer(serializers.Serializer):
            id = serializers.UUIDField()
            name = serializers.CharField()
            prefix = serializers.CharField()
            owner = serializers.CharField(source="user.label")
            owner_id = serializers.UUIDField(source="user.id")
            project = serializers.CharField(source="project.slug")
            scopes = serializers.ListField(child=serializers.CharField())
            created_at = serializers.DateTimeField()
            expires_at = serializers.DateTimeField()
            last_used_at = serializers.DateTimeField(allow_null=True)
            expired = serializers.BooleanField()

        token = TokenSerializer()
        secret = serializers.CharField(help_text="Shown once")

    def post(self, request: Request, project: str, account: str) -> Response:
        user = get_object_or_404(User, id=account, project__slug=project)
        token, secret = token_create(owner=user, project=project_get(slug=project), **self.read(request))
        return self.answer({"token": token, "secret": secret})


class ServiceTokenRevokeApi(BaseApi):
    scope = Scope.TOKEN_WRITE

    class OutputSerializer(serializers.Serializer):
        revoked = serializers.BooleanField()

    def post(self, request: Request, project: str, token: str) -> Response:
        token_revoke(token=get_object_or_404(Token, id=token, project__slug=project, user__kind="service"))
        return self.answer({"revoked": True})
