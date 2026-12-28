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
from datenstrecke.registry.selectors.versions import evaluation_get, model_version_get
from datenstrecke.registry.services.questions import counterfactuals_search, file_score, snapshot_ask, versions_compare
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


class ModelTreeGetApi(BaseApi):
    """One of the trees of a version. A model that is not made of trees has none."""

    scope = Scope.MODEL_READ

    class FilterSerializer(serializers.Serializer):
        number = serializers.IntegerField(default=0, min_value=0, help_text="Counted from 0")
        depth = serializers.IntegerField(default=4, min_value=1, max_value=8)

    class OutputSerializer(serializers.Serializer):
        total = serializers.IntegerField(help_text="How many trees the model has")
        tree = inline_serializer(
            allow_null=True,
            fields={
                "number": serializers.IntegerField(),
                "unit": serializers.CharField(help_text="What the values are: a share, a value or a score"),
                "nodes": inline_serializer(
                    many=True,
                    fields={
                        "parent": serializers.IntegerField(allow_null=True, help_text="Its place in this list"),
                        "rule": serializers.CharField(allow_blank=True),
                        "rows": serializers.IntegerField(allow_null=True),
                        "value": serializers.FloatField(allow_null=True),
                        "label": serializers.CharField(allow_blank=True),
                        "leaf": serializers.BooleanField(),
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
            project=found, environment=self.env, snapshot=snapshot, type="tree", **filters_serializer.validated_data
        )
        data = self.OutputSerializer(answer).data
        return Response(data)


class ModelTogetherGetApi(BaseApi):
    """What a version says when two features change at once, on average over some of its training data."""

    scope = Scope.MODEL_READ

    class FilterSerializer(serializers.Serializer):
        first = serializers.CharField(trim_whitespace=False, help_text="The feature across")
        second = serializers.CharField(trim_whitespace=False, help_text="The feature up")

    class OutputSerializer(serializers.Serializer):
        features = serializers.ListField(child=serializers.CharField())
        values = serializers.ListField(
            child=serializers.ListField(child=serializers.JSONField()), help_text="What was tried of each feature"
        )
        average = serializers.DictField(
            child=serializers.ListField(child=serializers.ListField(child=serializers.FloatField())),
            help_text="By outcome: a list for each value of the second feature, with a number for each of the first",
        )

    def get(self, request: Request, project: str, node: str, fingerprint: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        found = project_get(slug=project)
        snapshot = model_version_get(project=found, node=node, fingerprint=fingerprint)
        features = [filters_serializer.validated_data[name] for name in ("first", "second")]
        answer = snapshot_ask(
            project=found, environment=self.env, snapshot=snapshot, type="together", features=features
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
