import json

from django.http import StreamingHttpResponse
from drf_spectacular.types import OpenApiTypes
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.audit import audit_list
from datenstrecke.api.base import BaseApi
from datenstrecke.api.pagination import Pagination, get_paginated_response
from datenstrecke.api.request import Request


class AuditListApi(BaseApi):
    """The audit log of a project, newest entry first. It also holds what was refused or has failed."""

    scope = Scope.AUDIT_READ
    pagination_class = Pagination

    class FilterSerializer(serializers.Serializer):
        search = serializers.CharField(
            default="", allow_blank=True, help_text="Part of a principal, an operation or a target"
        )

    class OutputSerializer(serializers.Serializer):
        id = serializers.IntegerField()
        created_at = serializers.DateTimeField()
        principal = serializers.CharField()
        token = serializers.CharField()
        operation = serializers.CharField()
        scope = serializers.CharField()
        project = serializers.CharField()
        environment = serializers.CharField()
        target = serializers.CharField()
        outcome = serializers.CharField()

    def get(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        return get_paginated_response(
            pagination_class=self.pagination_class,
            serializer_class=self.OutputSerializer,
            queryset=audit_list(project=project, filters=filters_serializer.validated_data),
            request=request,
            view=self,
        )


class InstanceAuditListApi(BaseApi):
    """The audit log of the instance and of every project, newest entry first."""

    scope = Scope.INSTANCE_ADMIN
    pagination_class = Pagination

    class FilterSerializer(serializers.Serializer):
        search = serializers.CharField(
            default="", allow_blank=True, help_text="Part of a principal, an operation or a target"
        )

    class OutputSerializer(serializers.Serializer):
        id = serializers.IntegerField()
        created_at = serializers.DateTimeField()
        principal = serializers.CharField()
        token = serializers.CharField()
        operation = serializers.CharField()
        scope = serializers.CharField()
        project = serializers.CharField()
        environment = serializers.CharField()
        target = serializers.CharField()
        outcome = serializers.CharField()

    def get(self, request: Request) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        return get_paginated_response(
            pagination_class=self.pagination_class,
            serializer_class=self.OutputSerializer,
            queryset=audit_list(filters=filters_serializer.validated_data),
            request=request,
            view=self,
        )


class AuditExportApi(BaseApi):
    """The log of a project as JSON lines."""

    scope = Scope.AUDIT_READ
    audited = True
    responses = {(200, "application/x-ndjson"): OpenApiTypes.STR}

    class OutputSerializer(serializers.Serializer):
        """One line."""

        id = serializers.IntegerField()
        created_at = serializers.DateTimeField()
        principal = serializers.CharField()
        token = serializers.CharField()
        operation = serializers.CharField()
        scope = serializers.CharField()
        project = serializers.CharField()
        environment = serializers.CharField()
        target = serializers.CharField()
        outcome = serializers.CharField()

    def get(self, request: Request, project: str) -> StreamingHttpResponse:
        entries = audit_list(project=project).order_by("id").iterator(chunk_size=500)
        lines = (json.dumps(self.OutputSerializer(entry).data) + "\n" for entry in entries)
        response = StreamingHttpResponse(lines, content_type="application/x-ndjson")
        response["Content-Disposition"] = f'attachment; filename="{project}-audit.jsonl"'
        return response
