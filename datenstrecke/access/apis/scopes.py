from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.scopes import scopes_by_kind
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.common.utils import get_object
from datenstrecke.users.models import User


class ScopeListApi(BaseApi):
    """What the caller may do in a project. The Studio disables the rest and names the missing scope."""

    class OutputSerializer(serializers.Serializer):
        prod = serializers.ListField(child=serializers.CharField())
        dev = serializers.ListField(child=serializers.CharField())

    def get(self, request: Request, project: str) -> Response:
        scopes = scopes_by_kind(user=request.user, project=project)
        data = self.OutputSerializer(scopes).data
        return Response(data)


class PrincipalScopeListApi(BaseApi):
    """What a person or a service account may do in a project: in `prod`, and in the environment of a branch."""

    scope = Scope.MEMBER_READ

    class OutputSerializer(serializers.Serializer):
        prod = serializers.ListField(child=serializers.CharField())
        dev = serializers.ListField(child=serializers.CharField())

    def get(self, request: Request, project: str, principal: str) -> Response:
        scopes = scopes_by_kind(user=get_object(User, id=principal), project=project)
        data = self.OutputSerializer(scopes).data
        return Response(data)
