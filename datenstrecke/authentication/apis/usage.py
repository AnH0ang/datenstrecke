from django.utils.translation import gettext_noop as _
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.users.services import user_usage_answer


class UsageAnswerApi(BaseApi):
    """Say whether usage data of the caller may go to PostHog. The audit log keeps every answer."""

    class InputSerializer(serializers.Serializer):
        allowed = serializers.BooleanField()

    class OutputSerializer(serializers.Serializer):
        usage_allowed = serializers.BooleanField()

    def post(self, request: Request) -> Response:
        if request.auth:
            raise ApplicationError(_("A token cannot agree for a person"), code="needs_session")
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = user_usage_answer(user=request.user, **serializer.validated_data)
        self.audit_target = "allowed" if user.usage_allowed else "refused"
        data = self.OutputSerializer(user).data
        return Response(data)
