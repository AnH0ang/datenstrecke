from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.explorations.services import exploration_run
from datenstrecke.projects.selectors.projects import project_get


class ProfileGetApi(BaseApi):
    """Statistics of a dataset, computed now: for one without a snapshot, or with a snapshot from before them."""

    scope = Scope.DATASET_READ

    class FilterSerializer(serializers.Serializer):
        snapshot = serializers.CharField(
            allow_blank=True, default="", help_text="The fingerprint of an older snapshot. Empty is the current one"
        )

    class OutputSerializer(serializers.Serializer):
        rows = serializers.IntegerField()
        columns = inline_serializer(
            many=True,
            fields={
                "name": serializers.CharField(),
                "type": serializers.CharField(),
                "nulls": serializers.IntegerField(),
                "distinct": serializers.IntegerField(allow_null=True),
                "min": serializers.JSONField(allow_null=True),
                "max": serializers.JSONField(allow_null=True),
                "mean": serializers.FloatField(allow_null=True),
                "std": serializers.FloatField(allow_null=True),
                "zeros": serializers.IntegerField(allow_null=True),
                "q05": serializers.FloatField(allow_null=True),
                "q25": serializers.FloatField(allow_null=True),
                "median": serializers.FloatField(allow_null=True),
                "q75": serializers.FloatField(allow_null=True),
                "q95": serializers.FloatField(allow_null=True),
                "outliers": serializers.IntegerField(allow_null=True),
                "histogram": inline_serializer(
                    many=True,
                    fields={
                        "label": serializers.CharField(allow_blank=True),
                        "count": serializers.IntegerField(),
                    },
                ),
            },
        )

    def get(self, request: Request, project: str, node: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        profile = exploration_run(
            project=project_get(slug=project),
            environment=self.env,
            type="profile",
            node=node,
            **filters_serializer.validated_data,
        )
        data = self.OutputSerializer(profile).data
        return Response(data)
