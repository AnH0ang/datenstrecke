from django.contrib.auth import logout
from django.utils.translation import gettext_noop as _
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.authentication.services.deletions import account_delete
from datenstrecke.core.exceptions import ApplicationError


class AccountDeleteApi(BaseApi):
    """Delete the account of the caller, with everything that says who they are.

    What they have built stays, and says that a deleted account has made it. The commits in the repositories of projects
    keep their author. It takes a session, because a token must not be able to do that.
    """

    class InputSerializer(serializers.Serializer):
        confirm = serializers.CharField(help_text="The e-mail address of the account")

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if request.auth:
            self.permission_denied(request, message="Sign in to delete your account")
        if serializer.validated_data["confirm"].strip().lower() != request.user.email:
            raise ApplicationError(_("Repeat the e-mail address of your account"), code="confirm")
        account_delete(user=request.user)
        # The log gets the name from the account as it is now.
        request.user.refresh_from_db()
        logout(request._request)
        data = self.OutputSerializer({"deleted": True}).data
        return Response(data)
