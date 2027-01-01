from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import ROLES, BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.flows.selectors import graph_get
from datenstrecke.projects.models import MAIN
from datenstrecke.projects.selectors.projects import project_get


class GraphGetApi(BaseApi):
    """The datasets and transforms of a branch or commit, with the problems that show without looking at data."""

    scope = Scope.FLOW_READ

    class FilterSerializer(serializers.Serializer):
        ref = serializers.CharField(default=MAIN, help_text="Branch or commit")

    class OutputSerializer(serializers.Serializer):
        nodes = inline_serializer(
            many=True,
            fields={
                "node": serializers.CharField(),
                "role": serializers.ChoiceField(choices=ROLES),
                "flow": serializers.CharField(),
                "type": serializers.CharField(
                    allow_blank=True, help_text="Of the transform, or of what writes the dataset"
                ),
                "kind": serializers.CharField(allow_blank=True, help_text="Of a dataset: table, model or evaluation"),
                "description": serializers.CharField(allow_blank=True),
                "owner": serializers.CharField(allow_blank=True, help_text="Of a dataset: who answers for it"),
                "tags": serializers.ListField(child=serializers.CharField()),
                "trust": serializers.ChoiceField(choices=["certified", "deprecated"], allow_blank=True),
                "instead": serializers.CharField(allow_blank=True, help_text="What to use for a deprecated dataset"),
                "group": serializers.CharField(allow_null=True),
                "needs": serializers.ListField(
                    child=serializers.CharField(),
                    help_text="What a transform reads, or the transform that writes a dataset",
                ),
                "columns": serializers.DictField(child=serializers.CharField()),
            },
        )
        diagnostics = inline_serializer(
            many=True,
            fields={
                "severity": serializers.ChoiceField(choices=["error", "warning"]),
                "message": serializers.CharField(),
                "file": serializers.CharField(allow_blank=True),
                "node": serializers.CharField(allow_null=True),
                "field": serializers.CharField(allow_blank=True),
                "line": serializers.IntegerField(),
                "code": serializers.CharField(),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        graph = graph_get(project=project_get(slug=project), **filters_serializer.validated_data)
        data = self.OutputSerializer(graph).data
        return Response(data)
