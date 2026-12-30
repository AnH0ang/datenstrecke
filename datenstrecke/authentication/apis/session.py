from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.selectors import scopes_effective
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.throttling import ClientThrottle, RecoveryThrottle
from datenstrecke.api.utils import inline_serializer
from datenstrecke.authentication.selectors import (
    newcomers_create,
    password_reset_open,
    provider_list,
    second_factor_get,
    sign_up_open,
)
from datenstrecke.authentication.services.accounts import account_create
from datenstrecke.authentication.services.second_factors import sign_in_complete, sign_in_halve
from datenstrecke.common.utils import email_normalize
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.users.models import User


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
                "has_password": serializers.BooleanField(source="has_usable_password"),
            },
        )
        instance_scopes = serializers.ListField(child=serializers.CharField())
        password_sign_in = serializers.BooleanField()
        password_reset = serializers.BooleanField(help_text="Whether a forgotten password can be replaced by e-mail")
        sign_up = serializers.BooleanField()
        sign_up_projects = serializers.BooleanField(help_text="Whether who signs up can create projects")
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
                "password_reset": password_reset_open(),
                "sign_up": sign_up_open(),
                "sign_up_projects": newcomers_create(),
                "providers": provider_list(),
            }
        ).data
        return Response(data)


class SessionCreateApi(BaseApi):
    """Sign in with a password, where the installation allows it."""

    public = True
    throttle_classes = [ClientThrottle]

    class InputSerializer(serializers.Serializer):
        email = serializers.EmailField()
        password = serializers.CharField()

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
        second_factor = serializers.BooleanField(help_text="Whether `session_confirm` has to follow with a code")

    def post(self, request: Request) -> Response:
        if not settings.DATENSTRECKE_PASSWORD_SIGN_IN:
            raise ApplicationError("Sign in through the identity provider", code="password_disabled")
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        user = authenticate(request._request, username=email_normalize(values["email"]), password=values["password"])
        if not isinstance(user, User) or user.kind != User.Kind.PERSON:
            raise ApplicationError("The e-mail address or the password is wrong", code="wrong_credentials")
        if second_factor_get(user=user):
            logout(request._request)
            sign_in_halve(session=request._request.session, user=user)
            data = self.OutputSerializer({"user": None, "second_factor": True}).data
            return Response(data)
        login(request._request, user)
        data = self.OutputSerializer({"user": user, "second_factor": False}).data
        return Response(data)


class SessionConfirmApi(BaseApi):
    """The second step of a sign-in: a code of the authenticator app, or a recovery code."""

    public = True
    throttle_classes = [ClientThrottle, RecoveryThrottle]

    class InputSerializer(serializers.Serializer):
        code = serializers.CharField(max_length=32)

    class OutputSerializer(serializers.Serializer):
        user = inline_serializer(
            fields={
                "id": serializers.UUIDField(),
                "email": serializers.CharField(),
                "name": serializers.CharField(source="label"),
                "groups": serializers.ListField(child=serializers.CharField(), source="group_names"),
            }
        )
        wrong_codes = serializers.IntegerField(
            help_text="How many wrong codes came with the right password since the last sign-in. 0 for a few of them"
        )

    def post(self, request: Request) -> Response:
        if not settings.DATENSTRECKE_PASSWORD_SIGN_IN:
            raise ApplicationError("Sign in through the identity provider", code="password_disabled")
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user, wrong_codes = sign_in_complete(session=request._request.session, **serializer.validated_data)
        login(request._request, user, backend="django.contrib.auth.backends.ModelBackend")
        data = self.OutputSerializer({"user": user, "wrong_codes": wrong_codes}).data
        return Response(data)


class AccountCreateApi(BaseApi):
    """Sign up and in with a password. The account sees no project of others until somebody gives it a role."""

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
