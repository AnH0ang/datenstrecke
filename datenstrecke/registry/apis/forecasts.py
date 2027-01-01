from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.registry.selectors.versions import model_version_get
from datenstrecke.registry.services.questions import snapshot_ask


class ModelForecastApi(BaseApi):
    """How a series goes on after the last value that a version has seen, also with other plans than the usual ones."""

    scope = Scope.DATASET_PREVIEW

    class InputSerializer(serializers.Serializer):
        key = serializers.ListField(
            child=serializers.CharField(allow_blank=True),
            default=list,
            help_text="The values that name the series. Empty for a single one",
        )
        plans = serializers.DictField(
            child=serializers.ListField(child=serializers.JSONField(allow_null=True)),
            default=dict,
            help_text="For a column that is known in advance: a value for each step to come",
        )

    class OutputSerializer(serializers.Serializer):
        key = serializers.ListField(child=serializers.CharField(allow_blank=True))
        times = serializers.ListField(child=serializers.CharField())
        ahead = serializers.IntegerField(help_text="The place in `times` at which the future begins")
        actual = serializers.ListField(child=serializers.FloatField(allow_null=True))
        predicted = serializers.ListField(child=serializers.FloatField(allow_null=True))
        low = serializers.ListField(child=serializers.FloatField(allow_null=True))
        high = serializers.ListField(child=serializers.FloatField(allow_null=True))
        usual = serializers.ListField(
            child=serializers.FloatField(allow_null=True), help_text="Without the plans. Empty when there are none"
        )
        known = inline_serializer(
            many=True,
            help_text="The columns that can be planned",
            fields={
                "name": serializers.CharField(),
                "type": serializers.CharField(),
                "values": serializers.ListField(
                    child=serializers.JSONField(allow_null=True), help_text="One for each step to come"
                ),
                "assumed": serializers.BooleanField(help_text="Nobody gave them, so the last season is repeated"),
                "choices": serializers.ListField(child=serializers.CharField(), help_text="Of a text"),
            },
        )

    def post(self, request: Request, project: str, node: str, fingerprint: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        found = project_get(slug=project)
        snapshot = model_version_get(project=found, node=node, fingerprint=fingerprint)
        answer = snapshot_ask(
            project=found, environment=self.env, snapshot=snapshot, type="forecast", **serializer.validated_data
        )
        data = self.OutputSerializer(answer).data
        return Response(data)
