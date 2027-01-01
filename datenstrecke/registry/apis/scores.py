from django.http import HttpResponse
from django.utils.http import content_disposition_header
from drf_spectacular.types import OpenApiTypes
from rest_framework import serializers
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.registry.selectors.versions import model_version_get
from datenstrecke.registry.services.questions import counterfactuals_search, file_score, snapshot_ask
from datenstrecke.runs.selectors.exports import EXPORTS


class ModelScoreApi(BaseApi):
    """What a version of a model says about a row that somebody typed, and why."""

    scope = Scope.MODEL_READ
    audited = False

    class InputSerializer(serializers.Serializer):
        row = serializers.DictField(
            child=serializers.JSONField(allow_null=True), help_text="A value for each feature. A missing one is empty"
        )
        threshold = serializers.FloatField(allow_null=True, default=None, min_value=0.001, max_value=0.999)

    class OutputSerializer(serializers.Serializer):
        prediction = serializers.JSONField()
        outputs = inline_serializer(
            many=True,
            fields={
                "outcome": serializers.CharField(
                    allow_blank=True, help_text="The class or the cluster. Empty for a regression and for anomalies"
                ),
                "value": serializers.FloatField(help_text="Its probability, the predicted value or the score"),
                "usual": serializers.FloatField(allow_null=True, help_text="The average over the training data"),
            },
        )
        reasons = inline_serializer(
            many=True,
            fields={
                "feature": serializers.CharField(),
                "value": serializers.CharField(allow_null=True),
                "effect": serializers.FloatField(),
            },
        )

    def post(self, request: Request, project: str, node: str, fingerprint: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        found = project_get(slug=project)
        snapshot = model_version_get(project=found, node=node, fingerprint=fingerprint)
        answer = snapshot_ask(
            project=found, environment=self.env, snapshot=snapshot, type="score", **serializer.validated_data
        )
        data = self.OutputSerializer(answer).data
        return Response(data)


class ModelCounterfactualListApi(BaseApi):
    """The smallest changes of a row after which a version says something else.

    The values come from rows of the training data, so this takes the scope for seeing rows.
    """

    scope = Scope.DATASET_PREVIEW

    class InputSerializer(serializers.Serializer):
        row = serializers.DictField(child=serializers.JSONField(allow_null=True))
        threshold = serializers.FloatField(allow_null=True, default=None, min_value=0.001, max_value=0.999)
        outcome = serializers.CharField(allow_null=True, default=None, help_text="The class that is wanted")
        min = serializers.FloatField(allow_null=True, default=None, help_text="Of a regression: the smallest value")
        max = serializers.FloatField(allow_null=True, default=None, help_text="Of a regression: the largest value")
        fixed = serializers.ListField(
            child=serializers.CharField(), default=list, help_text="Features that cannot be changed"
        )

    class OutputSerializer(serializers.Serializer):
        already = serializers.BooleanField(help_text="The row has the wanted result as it is")
        found = inline_serializer(
            many=True,
            fields={
                "changes": inline_serializer(
                    many=True,
                    fields={
                        "feature": serializers.CharField(),
                        "before": serializers.JSONField(allow_null=True),
                        "after": serializers.JSONField(allow_null=True),
                    },
                ),
                "outcome": serializers.CharField(allow_blank=True),
                "value": serializers.FloatField(),
            },
        )

    def post(self, request: Request, project: str, node: str, fingerprint: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        found = project_get(slug=project)
        snapshot = model_version_get(project=found, node=node, fingerprint=fingerprint)
        answer = counterfactuals_search(
            project=found, environment=self.env, snapshot=snapshot, **serializer.validated_data
        )
        data = self.OutputSerializer(answer).data
        return Response(data)


class ModelFileScoreApi(BaseApi):
    """The rows of an uploaded CSV, Excel or Parquet file with the predictions of a version, as the same type of file.

    Neither the file nor the answer is kept.
    """

    scope = Scope.MODEL_READ
    parser_classes = [MultiPartParser]
    responses = {(200, media): OpenApiTypes.BINARY for media in EXPORTS.values()}

    class InputSerializer(serializers.Serializer):
        file = serializers.FileField(help_text="Up to 20 MB, with a column for each feature")
        threshold = serializers.FloatField(allow_null=True, default=None, min_value=0.001, max_value=0.999)

    def post(self, request: Request, project: str, node: str, fingerprint: str) -> HttpResponse:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        found = project_get(slug=project)
        snapshot = model_version_get(project=found, node=node, fingerprint=fingerprint)
        name, content = file_score(project=found, environment=self.env, snapshot=snapshot, **serializer.validated_data)
        response = HttpResponse(content, content_type=EXPORTS[name.rsplit(".", 1)[1]])
        response["Content-Disposition"] = content_disposition_header(as_attachment=True, filename=name)
        return response
