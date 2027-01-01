from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.utils.translation import gettext_noop as _
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.selectors.places import scopes_outside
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
from datenstrecke.authentication.services.second_factors import sign_in_complete, sign_in_halve
from datenstrecke.authentication.services.sign_in_codes import sign_in_code_create, sign_in_code_redeem
from datenstrecke.common.utils import email_normalize
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations.captcha import captcha_ready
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
                "usage_allowed": serializers.BooleanField(
                    allow_null=True,
                    help_text="Whether usage data may go to PostHog. Null until the person has answered",
                ),
            },
        )
        posthog = inline_serializer(
            allow_null=True,
            help_text="Where usage data goes of people who agree. Null when the installation collects none",
            fields={"token": serializers.CharField(), "host": serializers.CharField()},
        )
        imprint = serializers.CharField(help_text="Where the imprint of the operator is. Empty when none is set")
        privacy_policy = serializers.CharField(help_text="The same for their privacy policy")
        captcha_site_key = serializers.CharField(
            allow_blank=True, help_text="Turnstile shows with it that a person signs up. Empty without a captcha"
        )
        instance_scopes = serializers.ListField(
            child=serializers.CharField(),
            help_text="What the person may do on the instance, and `project:create` if any organization lets them",
        )
        title_bar = serializers.BooleanField(
            help_text="Whether the Studio draws the bar at the top of a window, so that the desktop app leaves it out"
        )
        password_sign_in = serializers.BooleanField()
        password_reset = serializers.BooleanField(help_text="Whether a forgotten password can be replaced by e-mail")
        sign_up = serializers.BooleanField(
            help_text="Whether anybody can make an account with a password, once a mail has proven the address"
        )
        sign_up_projects = serializers.BooleanField(help_text="Whether who signs up can create projects")
        providers = inline_serializer(
            many=True,
            fields={
                "id": serializers.CharField(),
                "name": serializers.CharField(),
                "url": serializers.CharField(help_text="Where a form of the sign-in page posts to"),
                "sign_up": serializers.BooleanField(help_text="Whether it also lets in who has no account yet"),
            },
        )

    def get(self, request: Request) -> Response:
        user = request.user if isinstance(request.user, User) else None
        data = self.OutputSerializer(
            {
                "user": user,
                "posthog": {"token": settings.POSTHOG_TOKEN, "host": settings.POSTHOG_HOST}
                if settings.POSTHOG_TOKEN
                else None,
                "imprint": settings.DATENSTRECKE_IMPRINT_URL,
                "privacy_policy": settings.DATENSTRECKE_PRIVACY_URL,
                "instance_scopes": scopes_outside(user=user) if user else [],
                "captcha_site_key": settings.TURNSTILE_SITE_KEY if captcha_ready() else "",
                "title_bar": True,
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
            raise ApplicationError(_("Sign in through the identity provider"), code="password_disabled")
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        user = authenticate(request._request, username=email_normalize(values["email"]), password=values["password"])
        if not isinstance(user, User) or user.kind != User.Kind.PERSON:
            raise ApplicationError(_("The e-mail address or the password is wrong"), code="wrong_credentials")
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
            raise ApplicationError(_("Sign in through the identity provider"), code="password_disabled")
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user, wrong_codes = sign_in_complete(session=request._request.session, **serializer.validated_data)
        login(request._request, user, backend="django.contrib.auth.backends.ModelBackend")
        data = self.OutputSerializer({"user": user, "wrong_codes": wrong_codes}).data
        return Response(data)


class SessionHandOverApi(BaseApi):
    """Make a code with which the desktop app signs in as the caller. It works once, for a minute."""

    class InputSerializer(serializers.Serializer):
        challenge = serializers.RegexField(
            r"^[A-Za-z0-9_-]{43}$",
            help_text="The SHA-256 of a secret that the app has made up, in base64url without padding",
        )

    class OutputSerializer(serializers.Serializer):
        code = serializers.CharField()

    def post(self, request: Request) -> Response:
        if request.auth:
            raise ApplicationError(_("A token cannot change how you sign in"), code="needs_session")
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        code = sign_in_code_create(user=request.user, **serializer.validated_data)
        data = self.OutputSerializer({"code": code}).data
        return Response(data)


class SessionRedeemApi(BaseApi):
    """Sign the desktop app in, with the code that a browser has made for it."""

    public = True
    throttle_classes = [ClientThrottle]

    class InputSerializer(serializers.Serializer):
        code = serializers.CharField(max_length=128)
        verifier = serializers.CharField(max_length=128, help_text="The secret behind the challenge")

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

        user = sign_in_code_redeem(**serializer.validated_data)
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
