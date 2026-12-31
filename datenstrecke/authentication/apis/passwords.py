from django.contrib.auth import update_session_auth_hash
from django.utils.translation import gettext_noop as _
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.throttling import AddressThrottle, ClientThrottle
from datenstrecke.authentication.services.passwords import password_change, password_forget, password_reset
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations.captcha import captcha_check


class PasswordChangeApi(BaseApi):
    """Choose another password. Every other session of the caller ends, and tokens go on working."""

    throttle_classes = [ClientThrottle]

    class InputSerializer(serializers.Serializer):
        current = serializers.CharField(max_length=128)
        password = serializers.CharField(max_length=128)

    class OutputSerializer(serializers.Serializer):
        changed = serializers.BooleanField()

    def post(self, request: Request) -> Response:
        if request.auth:
            raise ApplicationError(_("A token cannot change the password"), code="needs_session")
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = password_change(user=request.user, **serializer.validated_data)
        update_session_auth_hash(request._request, user)
        data = self.OutputSerializer({"changed": True}).data
        return Response(data)


class PasswordForgetApi(BaseApi):
    """Ask for a link to choose a new password. The answer is the same whether the address has an account or not."""

    public = True
    throttle_classes = [ClientThrottle, AddressThrottle]

    class InputSerializer(serializers.Serializer):
        email = serializers.EmailField()
        captcha = serializers.CharField(
            max_length=2048,
            allow_blank=True,
            default="",
            help_text="The answer of Turnstile, if the session names a key",
        )

    class OutputSerializer(serializers.Serializer):
        asked = serializers.BooleanField()

    def post(self, request: Request) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        captcha_check(answer=values.pop("captcha"))
        password_forget(**values)
        data = self.OutputSerializer({"asked": True}).data
        return Response(data)


class PasswordResetApi(BaseApi):
    """Choose a new password with the link from a mail. It ends every session, and the person signs in afterwards."""

    public = True
    throttle_classes = [ClientThrottle]

    class InputSerializer(serializers.Serializer):
        secret = serializers.CharField(max_length=256, help_text="What the link has behind its #")
        password = serializers.CharField(max_length=128)
        revoke_tokens = serializers.BooleanField(default=False, help_text="Whether the tokens of the person end too")

    class OutputSerializer(serializers.Serializer):
        changed = serializers.BooleanField()

    def post(self, request: Request) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        password_reset(**serializer.validated_data)
        data = self.OutputSerializer({"changed": True}).data
        return Response(data)
