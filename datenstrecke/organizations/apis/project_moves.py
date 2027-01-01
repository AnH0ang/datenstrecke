from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.common.utils import get_object
from datenstrecke.organizations.models import Organization
from datenstrecke.organizations.services.organizations import project_move
from datenstrecke.projects.selectors.projects import project_get


class ProjectMoveApi(BaseApi):
    """Bring a project into another organization. Its members keep their roles in it. Datasets are shared inside of an
    organization only, so sharing with its old neighbours ends."""

    scope = Scope.INSTANCE_ADMIN

    class InputSerializer(serializers.Serializer):
        organization = serializers.CharField(max_length=48)

    class OutputSerializer(serializers.Serializer):
        slug = serializers.CharField()
        organization = serializers.CharField(source="organization.slug")

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        slug = serializer.validated_data["organization"]
        self.audit_target = slug
        moved = project_move(project=project_get(slug=project), organization=get_object(Organization, slug=slug))
        data = self.OutputSerializer(moved).data
        return Response(data)
