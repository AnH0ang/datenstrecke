from django.utils.translation import gettext_lazy as _
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.explorations.services import exploration_run
from datenstrecke.projects.selectors.projects import project_get

OPS = ["eq", "ne", "lt", "le", "gt", "ge", "contains", "starts_with", "null", "not_null"]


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
