from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.flows.selectors import code_get
from datenstrecke.projects.selectors.projects import project_get


class CodeGetApi(BaseApi):
    """A query or sql transform as Polars code."""

    scope = Scope.FLOW_READ
    audited = False

    class FilterSerializer(serializers.Serializer):
        env = serializers.CharField(help_text="Environment name")

    class InputSerializer(serializers.Serializer):
        """Unsaved text of flows and of the manifest, by path."""

        overrides = serializers.DictField(child=serializers.CharField(trim_whitespace=False), default=dict)
        node = serializers.CharField()

    class OutputSerializer(serializers.Serializer):
        code = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        environment = filters_serializer.validated_data["env"]
        code = code_get(project=project_get(slug=project), environment=environment, **serializer.validated_data)
        data = self.OutputSerializer({"code": code}).data
        return Response(data)
