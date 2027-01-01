from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.registry.selectors.versions import model_version_get
from datenstrecke.registry.services.questions import snapshot_ask


class ModelStrangestListApi(BaseApi):
    """The training rows that are the most unlike the others, for a version that finds anomalies."""

    scope = Scope.DATASET_PREVIEW

    class FilterSerializer(serializers.Serializer):
        limit = serializers.IntegerField(default=50, min_value=1, max_value=200)

    class OutputSerializer(serializers.Serializer):
        total = serializers.IntegerField(help_text="How many rows the version learned from")
        marked = serializers.IntegerField(help_text="How many of them are marked")
        columns = inline_serializer(
            many=True, fields={"name": serializers.CharField(), "type": serializers.CharField()}
        )
        features = serializers.ListField(child=serializers.CharField())
        rows = inline_serializer(
            many=True,
            help_text="The strangest first",
            fields={
                "values": serializers.DictField(child=serializers.JSONField(allow_null=True)),
                "score": serializers.FloatField(),
                "marked": serializers.BooleanField(),
                "reasons": inline_serializer(
                    many=True,
                    fields={
                        "feature": serializers.CharField(),
                        "value": serializers.CharField(allow_null=True),
                        "effect": serializers.FloatField(),
                    },
                ),
            },
        )

    def get(self, request: Request, project: str, node: str, fingerprint: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        found = project_get(slug=project)
        snapshot = model_version_get(project=found, node=node, fingerprint=fingerprint)
        answer = snapshot_ask(
            project=found,
            environment=self.env,
            snapshot=snapshot,
            type="strangest",
            **filters_serializer.validated_data,
        )
        data = self.OutputSerializer(answer).data
        return Response(data)
