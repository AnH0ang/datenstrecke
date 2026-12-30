from urllib.parse import quote, urlsplit

import segno
from django.conf import settings
from django.contrib.auth import update_session_auth_hash
from django.utils.translation import gettext_noop as _
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.throttling import ClientThrottle, RecoveryThrottle
from datenstrecke.api.utils import inline_serializer
from datenstrecke.authentication.models import SecondFactor
from datenstrecke.authentication.selectors import second_factor_get, second_factor_list
from datenstrecke.authentication.services.second_factors import (
    second_factor_begin,
    second_factor_check,
    second_factor_confirm,
    second_factor_remove,
)
from datenstrecke.common.utils import get_object
from datenstrecke.core.exceptions import ApplicationError


class SecondFactorGetApi(BaseApi):
    """Whether the caller has a second factor, and how many recovery codes are left."""

    class OutputSerializer(serializers.Serializer):
        since = serializers.DateTimeField(allow_null=True, help_text="Empty without a second factor")
        recovery_codes = serializers.IntegerField()

    def get(self, request: Request) -> Response:
        factor = second_factor_get(user=request.user)
        values = {
            "since": factor and factor.confirmed_at,
            "recovery_codes": len(factor.recovery_codes if factor else []),
        }
        data = self.OutputSerializer(values).data
        return Response(data)


class SecondFactorBeginApi(BaseApi):
    """Make a key for an authenticator app. It changes nothing before a code confirms it."""

    class OutputSerializer(serializers.Serializer):
        key = serializers.CharField(help_text="For an app that scans nothing")
        picture = serializers.CharField(help_text="The key as a QR code, for the address of an image")

    def post(self, request: Request) -> Response:
        if request.auth:
            raise ApplicationError(_("A token cannot change how you sign in"), code="needs_session")
        factor = second_factor_begin(user=request.user)
        # An app shows the name of the installation next to the codes. Somebody can have accounts at two of them.
        host = urlsplit(settings.STUDIO_URL).hostname
        issuer = quote(f"datenstrecke {host}" if host else "datenstrecke")
        address = f"otpauth://totp/{issuer}:{quote(request.user.email)}?secret={factor.key}&issuer={issuer}"
        # Black on white in every theme, because some cameras read nothing else.
        picture = segno.make(address, error="m").svg_data_uri(scale=4, border=3, light="white")
        data = self.OutputSerializer({"key": factor.key, "picture": picture}).data
        return Response(data)


class SecondFactorConfirmApi(BaseApi):
    """Turn the second factor on with a first code. Every other session of the caller ends, and tokens go on working."""

    throttle_classes = [ClientThrottle]

    class InputSerializer(serializers.Serializer):
        password = serializers.CharField(max_length=128)
        code = serializers.CharField(max_length=32)
        revoke_tokens = serializers.BooleanField(default=False, help_text="Whether the tokens of the caller end too")

    class OutputSerializer(serializers.Serializer):
        recovery_codes = serializers.ListField(child=serializers.CharField(), help_text="Shown once")

    def post(self, request: Request) -> Response:
        if request.auth:
            raise ApplicationError(_("A token cannot change how you sign in"), code="needs_session")
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user, codes = second_factor_confirm(user=request.user, **serializer.validated_data)
        update_session_auth_hash(request._request, user)
        data = self.OutputSerializer({"recovery_codes": codes}).data
        return Response(data)


class SecondFactorRemoveApi(BaseApi):
    """Turn the own second factor off, with a code of the app or a recovery code."""

    throttle_classes = [ClientThrottle, RecoveryThrottle]

    class InputSerializer(serializers.Serializer):
        code = serializers.CharField(max_length=32)

    class OutputSerializer(serializers.Serializer):
        removed = serializers.BooleanField()

    def post(self, request: Request) -> Response:
        if request.auth:
            raise ApplicationError(_("A token cannot change how you sign in"), code="needs_session")
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        second_factor_check(user=request.user, **serializer.validated_data)
        second_factor_remove(user=request.user)
        data = self.OutputSerializer({"removed": True}).data
        return Response(data)


class SecondFactorListApi(BaseApi):
    """Everybody who signs in with a second factor."""

    scope = Scope.INSTANCE_ADMIN

    class OutputSerializer(serializers.Serializer):
        accounts = inline_serializer(
            many=True,
            fields={
                "id": serializers.UUIDField(source="user.id"),
                "name": serializers.CharField(source="user.label"),
                "email": serializers.CharField(source="user.email"),
                "since": serializers.DateTimeField(source="confirmed_at"),
            },
        )

    def get(self, request: Request) -> Response:
        data = self.OutputSerializer({"accounts": second_factor_list()}).data
        return Response(data)


class SecondFactorTakeApi(BaseApi):
    """Take the second factor away from somebody who has lost it. The password alone is enough again."""

    scope = Scope.INSTANCE_ADMIN

    class OutputSerializer(serializers.Serializer):
        removed = serializers.BooleanField()

    def post(self, request: Request, account: str) -> Response:
        user = get_object(SecondFactor.objects.select_related("user"), user_id=account).user
        self.audit_target = user.email
        if user == request.user:
            # Otherwise a session that somebody has left open would be enough.
            raise ApplicationError(
                _("Turn your own one off on the Account page, with a code"), code="own_second_factor"
            )
        second_factor_remove(user=user)
        data = self.OutputSerializer({"removed": True}).data
        return Response(data)
