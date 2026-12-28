from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.runs.selectors.snapshots import snapshot_get


class SnapshotGetApi(BaseApi):
    """One snapshot of a dataset that this environment built or used, with the statistics of its columns."""

    scope = Scope.DATASET_READ

    class OutputSerializer(serializers.Serializer):
        fingerprint = serializers.CharField()
        kind = serializers.CharField()
        rows = serializers.IntegerField(allow_null=True)
        size = serializers.IntegerField()
        commit = serializers.CharField(allow_blank=True)
        environment = serializers.CharField(help_text="Where it was built first")
        run = serializers.UUIDField(source="run_id", allow_null=True)
        built_at = serializers.DateTimeField()
        duration = serializers.FloatField()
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

    def get(self, request: Request, project: str, node: str, fingerprint: str) -> Response:
        snapshot = snapshot_get(
            project=project_get(slug=project), environment=self.env, node=node, fingerprint=fingerprint
        )
        data = self.OutputSerializer(snapshot).data
        return Response(data)
