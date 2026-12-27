from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import ROLES, BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects import repositories
from datenstrecke.projects.selectors.changes import change_get
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.projects.services.merge_requests import merge_request_set


class ChangeGetApi(BaseApi):
    """What a branch brings to `main`."""

    scope = Scope.FLOW_READ

    class FilterSerializer(serializers.Serializer):
        branch = serializers.CharField()

    class OutputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        base = serializers.CharField()
        head = serializers.CharField()
        ahead = serializers.IntegerField()
        behind = serializers.IntegerField()
        files = inline_serializer(
            many=True,
            fields={
                "path": serializers.CharField(),
                "status": serializers.ChoiceField(choices=["added", "changed", "removed"]),
                "before": serializers.CharField(allow_null=True),
                "after": serializers.CharField(allow_null=True),
            },
        )
        nodes = inline_serializer(
            many=True,
            fields={
                "node": serializers.CharField(),
                "role": serializers.ChoiceField(choices=ROLES),
                "flow": serializers.CharField(),
                "type": serializers.CharField(allow_blank=True, help_text="Type of a transform, or kind of a dataset"),
                "status": serializers.ChoiceField(choices=["added", "changed", "removed"]),
            },
        )
        conflicts = serializers.DictField(child=serializers.CharField())
        request = inline_serializer(
            allow_null=True,
            fields={
                "title": serializers.CharField(),
                "description": serializers.CharField(),
                "author": serializers.CharField(source="author.label"),
                "created_at": serializers.DateTimeField(),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        branch = filters_serializer.validated_data["branch"]
        if not repositories.branch_exists(project, branch):
            raise serializers.ValidationError({"branch": f"No branch {branch}"})
        change = change_get(project=project_get(slug=project), branch=branch)
        data = self.OutputSerializer(change).data
        return Response(data)


class MergeRequestSetApi(BaseApi):
    scope = Scope.FLOW_WRITE

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        title = serializers.CharField(max_length=200)
        description = serializers.CharField(allow_blank=True, default="")

    class OutputSerializer(serializers.Serializer):
        title = serializers.CharField()
        description = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        merge_request = merge_request_set(
            project=project_get(slug=project), actor=request.user, **serializer.validated_data
        )
        data = self.OutputSerializer(merge_request).data
        return Response(data)
