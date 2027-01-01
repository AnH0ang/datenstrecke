from datetime import UTC, datetime

from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.common.utils import get_object
from datenstrecke.organizations.models import Organization
from datenstrecke.organizations.selectors.organizations import month_start, usage_list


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
