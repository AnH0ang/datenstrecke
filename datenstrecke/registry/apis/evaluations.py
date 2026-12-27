from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.registry.selectors.versions import evaluation_get


class EvaluationGetApi(BaseApi):
    """The curves, tables and explanations of one evaluation."""

    scope = Scope.MODEL_READ

    class OutputSerializer(serializers.Serializer):
        node = serializers.CharField()
        fingerprint = serializers.CharField()
        built_at = serializers.DateTimeField()
        metrics = serializers.DictField(child=serializers.FloatField())
        report = serializers.JSONField(source="manifest.report", allow_null=True)

    def get(self, request: Request, project: str, node: str, fingerprint: str) -> Response:
        snapshot = evaluation_get(project=project_get(slug=project), node=node, fingerprint=fingerprint)
        data = self.OutputSerializer(snapshot).data
        return Response(data)
