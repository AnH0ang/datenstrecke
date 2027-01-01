from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.runs.selectors.runs import log_list, run_get


class LogListApi(BaseApi):
    """Log text of one step after a cursor."""

    scope = Scope.RUN_READ

    class FilterSerializer(serializers.Serializer):
        node = serializers.CharField()
        after = serializers.IntegerField(default=0, min_value=0)

    class OutputSerializer(serializers.Serializer):
        text = serializers.CharField(allow_blank=True, trim_whitespace=False)
        cursor = serializers.IntegerField()

    def get(self, request: Request, project: str, run: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        found = run_get(project=project_get(slug=project), environment=self.env, run=run)
        text, cursor = log_list(run=found, **filters_serializer.validated_data)
        data = self.OutputSerializer({"text": text, "cursor": cursor}).data
        return Response(data)
