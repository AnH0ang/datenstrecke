from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.common.utils import get_object
from datenstrecke.organizations.models import Organization
from datenstrecke.organizations.services.organizations import organization_limits_set


class OrganizationLimitsSetApi(BaseApi):
    """What the operator allows an organization. Null goes back to the limit of the installation, and what is left out
    keeps its value."""

    scope = Scope.INSTANCE_ADMIN

    class InputSerializer(serializers.Serializer):
        projects = serializers.IntegerField(min_value=0, allow_null=True, required=False)
        steps = serializers.IntegerField(min_value=1, allow_null=True, required=False)
        notebooks = serializers.IntegerField(min_value=0, allow_null=True, required=False)
        memory_gb = serializers.FloatField(min_value=0.25, allow_null=True, required=False)
        cpus = serializers.IntegerField(min_value=1, allow_null=True, required=False)
        step_minutes = serializers.IntegerField(min_value=1, allow_null=True, required=False)
        storage_gb = serializers.FloatField(min_value=0, allow_null=True, required=False)
        compute_hours = serializers.FloatField(min_value=0, allow_null=True, required=False)
        model_tokens = serializers.IntegerField(min_value=0, allow_null=True, required=False)
        pools = serializers.ListField(child=serializers.SlugField(max_length=64), required=False)

    class OutputSerializer(serializers.Serializer):
        slug = serializers.CharField()

    def post(self, request: Request, organization: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        found = get_object(Organization, slug=organization)
        self.audit_target = ", ".join(f"{name}={value}" for name, value in serializer.validated_data.items())
        data = self.OutputSerializer(organization_limits_set(organization=found, data=serializer.validated_data)).data
        return Response(data)
