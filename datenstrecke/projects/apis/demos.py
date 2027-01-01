from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.places import organization_creatable
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.projects.services.demos import demo_open


class DemoOpenApi(BaseApi):
    """The demo project of the caller. The first call creates it from the churn example and builds it in `prod`."""

    scope = Scope.PROJECT_CREATE

    class OutputSerializer(serializers.Serializer):
        slug = serializers.CharField()

    def scopes_needed(self, request: Request) -> list[Scope]:
        """The scope counts in the organization, and any will do."""
        return []

    def post(self, request: Request) -> Response:
        place = organization_creatable(user=request.user, token=request.auth)
        if place is None:
            self.permission_denied(request, message=f"Missing scope {self.scope}")
        project = demo_open(actor=request.user, organization=place)
        data = self.OutputSerializer(project).data
        return Response(data)
