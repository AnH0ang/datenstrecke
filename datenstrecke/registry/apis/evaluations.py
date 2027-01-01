from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.scopes import scope_granted
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.registry.selectors.versions import evaluation_get
from datenstrecke.registry.services.questions import snapshot_ask, versions_compare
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


class EvaluationCompareApi(BaseApi):
    """How good up to four models are on the very same rows, the ones of an evaluation."""

    scope = Scope.MODEL_READ
    audited = False

    class InputSerializer(serializers.Serializer):
        versions = inline_serializer(
            many=True,
            fields={"node": serializers.CharField(), "fingerprint": serializers.CharField()},
            min_length=2,
            max_length=4,
        )

    class OutputSerializer(serializers.Serializer):
        source = serializers.CharField(help_text="The dataset of the rows")
        rows = serializers.IntegerField()
        models = inline_serializer(
            many=True,
            fields={
                "node": serializers.CharField(),
                "fingerprint": serializers.CharField(),
                "metrics": serializers.DictField(child=serializers.FloatField()),
                "minimized": serializers.ListField(child=serializers.CharField()),
                "curves": serializers.JSONField(help_text="By class, and then by the name of the curve"),
            },
        )

    def post(self, request: Request, project: str, node: str, fingerprint: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        found = project_get(slug=project)
        snapshot = evaluation_get(project=found, node=node, fingerprint=fingerprint)
        answer = versions_compare(project=found, environment=self.env, snapshot=snapshot, **serializer.validated_data)
        data = self.OutputSerializer(answer).data
        return Response(data)


class EvaluationRowListApi(BaseApi):
    """The rows behind a cell of the confusion matrix, or those that are predicted the worst."""

    scope = Scope.DATASET_PREVIEW

    class InputSerializer(serializers.Serializer):
        actual = serializers.CharField(allow_null=True, default=None, help_text="The true class. Empty is any")
        predicted = serializers.CharField(allow_null=True, default=None, help_text="The predicted class. Empty is any")
        threshold = serializers.FloatField(allow_null=True, default=None, min_value=0.001, max_value=0.999)
        limit = serializers.IntegerField(default=50, min_value=1, max_value=200)

    class OutputSerializer(serializers.Serializer):
        total = serializers.IntegerField()
        columns = inline_serializer(
            many=True, fields={"name": serializers.CharField(), "type": serializers.CharField()}
        )
        target = serializers.CharField(help_text="The column that the model predicts")
        features = serializers.ListField(child=serializers.CharField())
        outcomes = serializers.ListField(child=serializers.CharField(allow_blank=True))
        rows = inline_serializer(
            many=True,
            fields={
                "values": serializers.DictField(child=serializers.JSONField(allow_null=True)),
                "actual": serializers.JSONField(allow_null=True),
                "predicted": serializers.JSONField(allow_null=True),
                "outputs": serializers.ListField(child=serializers.FloatField(), help_text="One for each outcome"),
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

    def post(self, request: Request, project: str, node: str, fingerprint: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        found = project_get(slug=project)
        snapshot = evaluation_get(project=found, node=node, fingerprint=fingerprint)
        answer = snapshot_ask(
            project=found, environment=self.env, snapshot=snapshot, type="rows", **serializer.validated_data
        )
        data = self.OutputSerializer(answer).data
        return Response(data)
