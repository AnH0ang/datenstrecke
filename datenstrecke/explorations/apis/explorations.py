import json

from django.http import HttpResponse, StreamingHttpResponse
from django.utils.translation import gettext_lazy as _
from drf_spectacular.types import OpenApiTypes
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors import scope_granted
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.explorations.services import exploration_rows, exploration_run, query_export, request_try
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.runs.selectors.exports import EXPORTS

ARROW = "application/vnd.apache.arrow.stream"
OPS = ["eq", "ne", "lt", "le", "gt", "ge", "contains", "starts_with", "null", "not_null"]


class RowListApi(BaseApi):
    """One page of the rows of a dataset, filtered and sorted over all of them, as an Arrow stream.

    The header `X-Preview` holds the number of rows that fit the filters.
    """

    scope = Scope.DATASET_PREVIEW
    responses = {(200, ARROW): OpenApiTypes.BINARY}

    class InputSerializer(serializers.Serializer):
        filters = inline_serializer(
            many=True,
            default=list,
            fields={
                "column": serializers.CharField(trim_whitespace=False),
                "op": serializers.ChoiceField(choices=OPS),
                "value": serializers.CharField(
                    allow_blank=True, default="", trim_whitespace=False, help_text="Read by the type of the column"
                ),
            },
        )
        sort = serializers.CharField(allow_blank=True, default="", trim_whitespace=False, help_text="A column")
        descending = serializers.BooleanField(default=False)
        offset = serializers.IntegerField(default=0, min_value=0)
        rows = serializers.IntegerField(default=1000, min_value=1, max_value=10_000)
        snapshot = serializers.CharField(
            allow_blank=True, default="", help_text="The fingerprint of an older snapshot. Empty is the current one"
        )

    def post(self, request: Request, project: str, node: str) -> HttpResponse:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        answer, data = exploration_rows(
            project=project_get(slug=project), environment=self.env, node=node, **serializer.validated_data
        )
        response = HttpResponse(data, content_type=ARROW)
        response["X-Preview"] = json.dumps(answer)
        return response


class QueryRunApi(BaseApi):
    """The first rows of a Polars SQL query over the datasets of a project, as an Arrow stream.

    The header `X-Preview` holds the number of all its rows. A query reads datasets only, and changes nothing.
    """

    scope = Scope.DATASET_PREVIEW
    responses = {(200, ARROW): OpenApiTypes.BINARY}

    class InputSerializer(serializers.Serializer):
        query = serializers.CharField(help_text="One SELECT. A dataset is a table with its name")
        rows = serializers.IntegerField(default=1000, min_value=1, max_value=10_000)

    def post(self, request: Request, project: str) -> HttpResponse:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        answer, data = exploration_rows(
            project=project_get(slug=project), environment=self.env, **serializer.validated_data
        )
        # For the audit log, which names what somebody has seen.
        self.kwargs["datasets"] = ", ".join(answer["datasets"])
        response = HttpResponse(data, content_type=ARROW)
        response["X-Preview"] = json.dumps(answer)
        return response


class QueryExportApi(BaseApi):
    """All rows of a Polars SQL query over the datasets of a project, as a file."""

    scope = Scope.DATASET_EXPORT
    responses = {(200, media): OpenApiTypes.BINARY for media in EXPORTS.values()}

    class InputSerializer(serializers.Serializer):
        query = serializers.CharField(help_text="One SELECT. A dataset is a table with its name")
        file = serializers.ChoiceField(choices=list(EXPORTS), default="parquet", help_text="The type of the file")

    def post(self, request: Request, project: str) -> StreamingHttpResponse:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        ending = serializer.validated_data["file"]
        answer, chunks = query_export(
            project=project_get(slug=project),
            environment=self.env,
            query=serializer.validated_data["query"],
            ending=ending,
        )
        # For the audit log, which names what somebody has seen.
        self.kwargs["datasets"] = ", ".join(answer["datasets"])
        response = StreamingHttpResponse(chunks, content_type=EXPORTS[ending])
        response["Content-Disposition"] = f'attachment; filename="result.{ending}"'
        return response


class ChartCreateApi(BaseApi):
    """The numbers behind a chart of a dataset, or of a query over the datasets."""

    scope = Scope.DATASET_PREVIEW

    class InputSerializer(serializers.Serializer):
        node = serializers.CharField(allow_blank=True, default="", help_text="A dataset")
        query = serializers.CharField(allow_blank=True, default="", help_text="One SELECT, in the place of a dataset")
        snapshot = serializers.CharField(
            allow_blank=True, default="", help_text="The fingerprint of an older snapshot of the dataset"
        )
        filters = inline_serializer(
            many=True,
            default=list,
            fields={
                "column": serializers.CharField(trim_whitespace=False),
                "op": serializers.ChoiceField(choices=OPS),
                "value": serializers.CharField(
                    allow_blank=True, default="", trim_whitespace=False, help_text="Read by the type of the column"
                ),
            },
        )
        kind = serializers.ChoiceField(
            choices=["bar", "line", "area", "histogram", "scatter", "box", "heatmap", "figure"],
            help_text="figure is one number, without an axis",
        )
        x = serializers.CharField(
            allow_blank=True, default="", trim_whitespace=False, help_text="The column on the axis"
        )
        y = serializers.CharField(allow_blank=True, default="", trim_whitespace=False, help_text="What is measured")
        measure = serializers.ChoiceField(
            choices=["count", "sum", "mean", "median", "min", "max", "distinct"], default="count"
        )
        color = serializers.CharField(
            allow_blank=True, default="", trim_whitespace=False, help_text="A column with a color for each value"
        )
        row = serializers.CharField(
            allow_blank=True, default="", trim_whitespace=False, help_text="For a heat map: the vertical axis"
        )
        every = serializers.ChoiceField(
            choices=["auto", "hour", "day", "week", "month", "quarter", "year"],
            default="auto",
            help_text="For a time: how long each place on the axis is",
        )
        bins = serializers.IntegerField(default=20, min_value=2, max_value=200, help_text="For numbers: about how many")
        limit = serializers.IntegerField(default=20, min_value=1, max_value=100, help_text="For text: how many values")
        share = serializers.BooleanField(default=False, help_text="Each color as its share of the whole")
        log = serializers.BooleanField(default=False, help_text="A logarithmic axis for what is measured")
        references = inline_serializer(
            many=True,
            default=list,
            fields={
                "value": serializers.FloatField(),
                "label": serializers.CharField(allow_blank=True, default=""),
            },
            help_text="Lines across the chart, such as a target",
        )
        trend = serializers.CharField(
            allow_blank=True,
            default="",
            trim_whitespace=False,
            help_text="For a figure: a column with dates. The answer then has a point for each period",
        )

        def validate(self, attrs: dict) -> dict:
            if bool(attrs["node"]) == bool(attrs["query"]):
                raise serializers.ValidationError(_("Give either node or query"))
            if attrs["snapshot"] and attrs["query"]:
                raise serializers.ValidationError(_("A query reads the current snapshots"))
            return attrs

    class OutputSerializer(serializers.Serializer):
        axis = serializers.ChoiceField(choices=["category", "number", "time"])
        places = serializers.ListField(
            child=serializers.JSONField(), help_text="Every place on the axis in order, also one without a point"
        )
        step = serializers.FloatField(allow_null=True, help_text="How wide a place is, for numbers in bins")
        every = serializers.CharField(allow_blank=True, help_text="How long a place is, for a time")
        row_axis = inline_serializer(
            allow_null=True,
            fields={
                "axis": serializers.ChoiceField(choices=["category", "number", "time"]),
                "places": serializers.ListField(child=serializers.JSONField()),
                "step": serializers.FloatField(allow_null=True),
                "every": serializers.CharField(allow_blank=True),
                "left_out": serializers.IntegerField(),
            },
            help_text="The vertical axis of a heat map",
        )
        series = serializers.ListField(child=serializers.CharField(allow_blank=True))
        points = inline_serializer(
            many=True,
            fields={
                "x": serializers.JSONField(allow_null=True),
                "y": serializers.FloatField(allow_null=True, help_text="For a box plot: the median"),
                "series": serializers.CharField(allow_blank=True),
                "row": serializers.JSONField(
                    allow_null=True, help_text="For a heat map: its place on the vertical axis"
                ),
                "low": serializers.FloatField(allow_null=True),
                "q25": serializers.FloatField(allow_null=True),
                "q75": serializers.FloatField(allow_null=True),
                "high": serializers.FloatField(allow_null=True),
            },
        )
        rows = serializers.IntegerField(help_text="Rows that the chart is made of")
        drawn = serializers.IntegerField(allow_null=True, help_text="For a scatter chart: how many of them it shows")
        left_out = serializers.IntegerField(help_text="Values of a text that did not fit on the axis")

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        chart = exploration_run(
            project=project_get(slug=project), environment=self.env, type="chart", **serializer.validated_data
        )
        # For the audit log, which names what somebody has seen.
        self.kwargs["datasets"] = ", ".join(chart["datasets"])
        data = self.OutputSerializer(chart).data
        return Response(data)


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


class RequestTryApi(BaseApi):
    """Send one request to a web service through its connection, and see the answer as it came.

    It helps to find out where the rows are. A secret that the service repeats is blanked out. A POST can change
    something in the service, so it takes the scopes of a build as well.
    """

    scope = Scope.DATASET_PREVIEW

    class InputSerializer(serializers.Serializer):
        request = serializers.DictField(help_text="As in a dataset, such as path, params, body, rows and pages")
        format = serializers.CharField(allow_null=True, default=None, help_text="Told by the answer when omitted")
        options = serializers.DictField(default=dict)

    class OutputSerializer(serializers.Serializer):
        address = serializers.CharField()
        status = serializers.IntegerField()
        reason = serializers.CharField(allow_blank=True)
        seconds = serializers.FloatField()
        size = serializers.IntegerField(help_text="Bytes")
        text = serializers.CharField(allow_blank=True, help_text="The answer. JSON is indented, with shortened lists")
        lists = inline_serializer(
            many=True,
            fields={"path": serializers.CharField(allow_blank=True), "rows": serializers.IntegerField()},
            help_text="The lists in a JSON answer, where the rows can be",
        )
        rows = serializers.IntegerField(allow_null=True, help_text="Rows that were found. null after an error")
        columns = inline_serializer(
            many=True, fields={"name": serializers.CharField(), "type": serializers.CharField()}
        )
        next = serializers.CharField(allow_blank=True, help_text="How the next page would be asked for")
        error = serializers.CharField(allow_blank=True, help_text="Why the answer cannot be read like this")

    def post(self, request: Request, project: str, name: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        asked = serializer.validated_data["request"]
        if asked.get("method", "GET") != "GET":
            path = str(asked.get("path", "")).partition("?")[0]
            self.audit_target = f"{name}: {asked['method']} {''.join(filter(str.isprintable, path))}".rstrip()
            for scope in (Scope.FLOW_RUN, Scope.CONNECTION_USE):
                if not scope_granted(
                    user=request.user, scope=scope, project=project, environment=self.env, token=request.auth
                ):
                    self.permission_denied(request, message=f"Missing scope {scope}")
        answer = request_try(
            project=project_get(slug=project), environment=self.env, connection=name, **serializer.validated_data
        )
        data = self.OutputSerializer(answer).data
        return Response(data)
