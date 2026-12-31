from datetime import UTC, datetime

from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors import organization_list_granted, scopes_effective
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.common.utils import get_object
from datenstrecke.organizations.limits import limits_get
from datenstrecke.organizations.models import SLUG, Organization
from datenstrecke.organizations.selectors.organizations import (
    compute_hours_used,
    model_tokens_used,
    month_start,
    organization_list_counted,
    storage_used,
    usage_list,
)
from datenstrecke.organizations.services.organizations import (
    organization_create,
    organization_delete,
    organization_limits_set,
    organization_update,
    project_move,
)
from datenstrecke.projects.selectors.projects import project_get


class OrganizationListApi(BaseApi):
    """The organizations that the caller belongs to, or all of them for an administrator of the instance."""

    class OutputSerializer(serializers.Serializer):
        organizations = inline_serializer(
            many=True,
            fields={
                "slug": serializers.CharField(),
                "name": serializers.CharField(),
                "projects": serializers.IntegerField(source="project_count"),
                "creates_projects": serializers.BooleanField(help_text="Whether the caller can create projects in it"),
                "created_at": serializers.DateTimeField(),
            },
        )

    def get(self, request: Request) -> Response:
        seen = organization_list_granted(user=request.user, scope=Scope.ORGANIZATION_READ, token=request.auth)
        open_to = organization_list_granted(user=request.user, scope=Scope.PROJECT_CREATE, token=request.auth)
        creatable = {*open_to.values_list("id", flat=True)}
        # `queryset | queryset` could not be counted afterwards.
        known = Organization.objects.filter(id__in={*seen.values_list("id", flat=True)} | creatable)
        organizations = organization_list_counted(known.order_by("name"))
        for organization in organizations:
            organization.creates_projects = organization.id in creatable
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


class OrganizationDeleteApi(BaseApi):
    """Delete an organization without projects. What it has used stays on record."""

    scope = Scope.INSTANCE_ADMIN

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, organization: str) -> Response:
        organization_delete(organization=get_object(Organization, slug=organization))
        data = self.OutputSerializer({"deleted": True}).data
        return Response(data)


class OrganizationUsageGetApi(BaseApi):
    """What each project has used in a month, also those that are deleted by now."""

    scope = Scope.ORGANIZATION_READ

    class FilterSerializer(serializers.Serializer):
        month = serializers.RegexField(
            r"^20\d\d-(0[1-9]|1[0-2])$", required=False, help_text="Such as `2026-12`. The current one by default"
        )

    class OutputSerializer(serializers.Serializer):
        month = serializers.CharField()
        projects = inline_serializer(
            many=True,
            fields={
                "project": serializers.CharField(),
                "step_seconds": serializers.FloatField(help_text="Steps of builds"),
                "task_seconds": serializers.FloatField(help_text="Plans, previews, checks and the like"),
                "notebook_seconds": serializers.FloatField(),
                "tokens": serializers.IntegerField(help_text="Of all language models"),
                "stored": serializers.IntegerField(help_text="The most bytes on a day of the month"),
            },
        )

    def get(self, request: Request, organization: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        found, month = get_object(Organization, slug=organization), filters_serializer.validated_data.get("month")
        start = datetime.strptime(month, "%Y-%m").replace(tzinfo=UTC) if month else month_start()
        projects = usage_list(organization=found, start=start)
        data = self.OutputSerializer({"month": f"{start:%Y-%m}", "projects": projects}).data
        return Response(data)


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
