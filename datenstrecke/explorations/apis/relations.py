from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.explorations.services import exploration_run
from datenstrecke.projects.selectors.projects import project_get


class RelationListApi(BaseApi):
    """How strongly the columns of a dataset go together, pair by pair or for one target."""

    scope = Scope.DATASET_READ

    class FilterSerializer(serializers.Serializer):
        target = serializers.CharField(
            allow_blank=True, default="", trim_whitespace=False, help_text="Compares one column with every other one"
        )
        snapshot = serializers.CharField(
            allow_blank=True, default="", help_text="The fingerprint of an older snapshot. Empty is the current one"
        )

    class OutputSerializer(serializers.Serializer):
        columns = serializers.ListField(child=serializers.CharField())
        skipped = serializers.ListField(
            child=serializers.CharField(), help_text="Nested columns, and text with too many values"
        )
        relations = inline_serializer(
            many=True,
            fields={
                "a": serializers.CharField(),
                "b": serializers.CharField(),
                "measure": serializers.ChoiceField(choices=["pearson", "correlation_ratio", "cramers_v"]),
                "value": serializers.FloatField(
                    allow_null=True, help_text="0 is not at all, 1 or -1 completely. null if it cannot be told"
                ),
            },
        )
        rows = serializers.IntegerField(help_text="Rows that were compared, taken evenly from all of them")
        total = serializers.IntegerField()

    def get(self, request: Request, project: str, node: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        found = exploration_run(
            project=project_get(slug=project),
            environment=self.env,
            type="relations",
            node=node,
            **filters_serializer.validated_data,
        )
        data = self.OutputSerializer(found).data
        return Response(data)
