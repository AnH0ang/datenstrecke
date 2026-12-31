from django.contrib.auth import login
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.throttling import AddressThrottle, ClientThrottle
from datenstrecke.api.utils import inline_serializer
from datenstrecke.authentication.services.sign_ups import account_create, sign_up_begin, sign_up_read
from datenstrecke.integrations.captcha import captcha_check


class SignUpBeginApi(BaseApi):
    """Ask for a link to make an account. The answer is the same whether the address has an account or not."""

    public = True
    throttle_classes = [ClientThrottle, AddressThrottle]

    class InputSerializer(serializers.Serializer):
        email = serializers.EmailField(max_length=150)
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
        sign_up_begin(**values)
        data = self.OutputSerializer({"asked": True}).data
        return Response(data)


class SignUpGetApi(BaseApi):
    """Which address a link is for. It takes a POST, because an address ends up in logs."""

    public = True
    audited = False
    throttle_classes = [ClientThrottle]

    class InputSerializer(serializers.Serializer):
        secret = serializers.CharField(max_length=1024, help_text="What the link has behind its #")

    class OutputSerializer(serializers.Serializer):
        email = serializers.CharField()

    def post(self, request: Request) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = sign_up_read(**serializer.validated_data)
        data = self.OutputSerializer({"email": email}).data
        return Response(data)


class AccountCreateApi(BaseApi):
    """Sign up with the link from a mail, and sign in with the new account. The link works once."""

    public = True
    throttle_classes = [ClientThrottle]

    class InputSerializer(serializers.Serializer):
        secret = serializers.CharField(max_length=1024, help_text="What the link has behind its #")
        name = serializers.CharField(max_length=150)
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
