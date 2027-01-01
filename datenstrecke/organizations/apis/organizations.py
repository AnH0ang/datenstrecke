from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.scopes import scopes_effective
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.common.utils import get_object
from datenstrecke.organizations.limits import limits_get
from datenstrecke.organizations.models import SLUG, Organization
from datenstrecke.organizations.selectors.organizations import (
    compute_hours_used,
    model_tokens_used,
    organization_list_known,
    storage_used,
)
from datenstrecke.organizations.services.organizations import (
    organization_create,
    organization_delete,
    organization_update,
)


class OrganizationListApi(BaseApi):
    """The organizations that the caller belongs to, or all of them for an administrator of the instance."""

    class OutputSerializer(serializers.Serializer):
        organizations = inline_serializer(
            many=True,
            fields={
                "slug": serializers.CharField(source="organization.slug"),
                "name": serializers.CharField(source="organization.name"),
                "projects": serializers.IntegerField(),
                "creates_projects": serializers.BooleanField(help_text="Whether the caller can create projects in it"),
                "created_at": serializers.DateTimeField(source="organization.created_at"),
            },
        )

    def get(self, request: Request) -> Response:
        organizations = organization_list_known(user=request.user, token=request.auth)
        data = self.OutputSerializer({"organizations": organizations}).data
        return Response(data)


class OrganizationCreateApi(BaseApi):
    """Create an organization, such as for a new customer. Its members are added afterwards."""

    scope = Scope.INSTANCE_ADMIN

    class InputSerializer(serializers.Serializer):
        slug = serializers.RegexField(SLUG, max_length=48)
        name = serializers.CharField(max_length=100)

    class OutputSerializer(serializers.Serializer):
        slug = serializers.CharField()
        name = serializers.CharField()

    def post(self, request: Request) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        organization = organization_create(actor=request.user, **serializer.validated_data)
        data = self.OutputSerializer(organization).data
        return Response(data)


class OrganizationGetApi(BaseApi):
    """One organization: its limits, what is used of them, and what the caller may do in it."""

    scope = Scope.ORGANIZATION_READ

    class OutputSerializer(serializers.Serializer):
        slug = serializers.CharField(source="organization.slug")
        name = serializers.CharField(source="organization.name")
        created_at = serializers.DateTimeField(source="organization.created_at")
        pools = serializers.ListField(
            child=serializers.CharField(),
            source="organization.pools",
            help_text="The pools that its transforms may name. Empty for every pool",
        )
        limits = inline_serializer(
            help_text="What counts for it. Null is without a limit",
            fields={
                "projects": serializers.IntegerField(allow_null=True),
                "steps": serializers.IntegerField(allow_null=True, help_text="Steps of builds at the same time"),
                "notebooks": serializers.IntegerField(allow_null=True, help_text="Sessions at the same time"),
                "memory_gb": serializers.FloatField(allow_null=True, help_text="For one process"),
                "cpus": serializers.IntegerField(allow_null=True, help_text="For one process"),
                "step_minutes": serializers.IntegerField(allow_null=True),
                "storage_gb": serializers.FloatField(allow_null=True),
                "compute_hours": serializers.FloatField(allow_null=True, help_text="In a month"),
                "model_tokens": serializers.IntegerField(
                    allow_null=True, help_text="In a month, of the models that the installation provides"
                ),
            },
        )
        used = inline_serializer(
            fields={
                "projects": serializers.IntegerField(),
                "storage_gb": serializers.FloatField(),
                "compute_hours": serializers.FloatField(help_text="In this month"),
                "model_tokens": serializers.IntegerField(help_text="In this month"),
            }
        )
        scopes = serializers.ListField(child=serializers.CharField())

    def get(self, request: Request, organization: str) -> Response:
        found = get_object(Organization, slug=organization)
        values = {
            "organization": found,
            "limits": limits_get(organization=found),
            "used": {
                "projects": found.projects.count(),
                "storage_gb": storage_used(organization=found) / 1024**3,
                "compute_hours": compute_hours_used(organization=found),
                "model_tokens": model_tokens_used(organization=found),
            },
            "scopes": scopes_effective(user=request.user, project="", environment="", organization=found.slug),
        }
        data = self.OutputSerializer(values).data
        return Response(data)


class OrganizationUpdateApi(BaseApi):
    """Rename an organization. The part of its address stays."""

    scope = Scope.ORGANIZATION_UPDATE

    class InputSerializer(serializers.Serializer):
        name = serializers.CharField(max_length=100)

    class OutputSerializer(serializers.Serializer):
        slug = serializers.CharField()
        name = serializers.CharField()

    def post(self, request: Request, organization: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        found = get_object(Organization, slug=organization)
        data = self.OutputSerializer(organization_update(organization=found, data=serializer.validated_data)).data
        return Response(data)


class OrganizationDeleteApi(BaseApi):
    """Delete an organization without projects. What it has used stays on record."""

    scope = Scope.INSTANCE_ADMIN

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, organization: str) -> Response:
        organization_delete(organization=get_object(Organization, slug=organization))
        data = self.OutputSerializer({"deleted": True}).data
        return Response(data)
