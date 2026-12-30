from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors import scope_granted
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.registry.selectors.versions import evaluation_get
from datenstrecke.runs.selectors.reports import report_shown


class EvaluationGetApi(BaseApi):
    """The curves, tables and explanations of one evaluation."""

    scope = Scope.MODEL_READ

    class OutputSerializer(serializers.Serializer):
        node = serializers.CharField()
        fingerprint = serializers.CharField()
        built_at = serializers.DateTimeField()
        metrics = serializers.DictField(child=serializers.FloatField())
        report = serializers.JSONField(allow_null=True)

    def get(self, request: Request, project: str, node: str, fingerprint: str) -> Response:
        snapshot = evaluation_get(project=project_get(slug=project), node=node, fingerprint=fingerprint)
        granted = scope_granted(
            user=request.user, scope=Scope.DATASET_PREVIEW, project=project, environment=self.env, token=request.auth
        )
        report = report_shown(report=snapshot.manifest.get("report"), granted=granted)
        found = {
            "node": snapshot.node,
            "fingerprint": snapshot.fingerprint,
            "built_at": snapshot.built_at,
            "metrics": snapshot.metrics,
            "report": report,
        }
        data = self.OutputSerializer(found).data
        return Response(data)
