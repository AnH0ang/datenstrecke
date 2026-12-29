from django.contrib.auth import login
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.throttling import ClientThrottle
from datenstrecke.api.utils import inline_serializer
from datenstrecke.authentication.services.invitations import invitation_accept, invitation_open


class InvitationGetApi(BaseApi):
    """What the link of an invitation is for. It takes a POST, because an address ends up in logs."""

    public = True
    audited = False
    throttle_classes = [ClientThrottle]

    class InputSerializer(serializers.Serializer):
        secret = serializers.CharField(max_length=128, help_text="What the link has behind its #")

    class OutputSerializer(serializers.Serializer):
        email = serializers.CharField(source="binding.email")
        role = serializers.CharField(source="binding.role.name")
        project = serializers.CharField(
            source="binding.project.slug", default="", help_text="Empty for a role on the instance"
        )
        invited_by = serializers.CharField(source="created_by.label", default="")
        expires_at = serializers.DateTimeField()

    def post(self, request: Request) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        invitation = invitation_open(**serializer.validated_data)
        data = self.OutputSerializer(invitation).data
        return Response(data)


class InvitationAcceptApi(BaseApi):
    """Choose a password, which makes the account that an invitation is for, and sign in. The link works once."""

    public = True
    throttle_classes = [ClientThrottle]

    class InputSerializer(serializers.Serializer):
        secret = serializers.CharField(max_length=128, help_text="What the link has behind its #")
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

        user = invitation_accept(**serializer.validated_data)
        login(request._request, user, backend="django.contrib.auth.backends.ModelBackend")
        data = self.OutputSerializer({"user": user}).data
        return Response(data)
