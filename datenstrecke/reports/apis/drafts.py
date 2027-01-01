from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.reports.services.numbers import report_draft_run


class ReportDraftApi(BaseApi):
    """The numbers of items as they are being edited, one answer for each. Nothing is saved."""

    scope = Scope.DATASET_PREVIEW

    class InputSerializer(serializers.Serializer):
        items = serializers.ListField(
            child=serializers.DictField(),
            max_length=100,
            help_text="Items as they would stand in the file of a report",
        )

    class OutputSerializer(serializers.Serializer):
        items = inline_serializer(
            many=True,
            fields={
                "datasets": serializers.ListField(child=serializers.CharField(), help_text="What it reads"),
                "built_at": serializers.DateTimeField(
                    allow_null=True,
                    help_text="When the oldest snapshot behind it was built. null when everything was read just now",
                ),
                "chart": inline_serializer(
                    allow_null=True,
                    fields={
                        "axis": serializers.ChoiceField(choices=["category", "number", "time"]),
                        "places": serializers.ListField(child=serializers.JSONField()),
                        "step": serializers.FloatField(allow_null=True),
                        "every": serializers.CharField(allow_blank=True),
                        "row_axis": inline_serializer(
                            allow_null=True,
                            fields={
                                "axis": serializers.ChoiceField(choices=["category", "number", "time"]),
                                "places": serializers.ListField(child=serializers.JSONField()),
                                "step": serializers.FloatField(allow_null=True),
                                "every": serializers.CharField(allow_blank=True),
                                "left_out": serializers.IntegerField(),
                            },
                        ),
                        "series": serializers.ListField(child=serializers.CharField(allow_blank=True)),
                        "points": inline_serializer(
                            many=True,
                            fields={
                                "x": serializers.JSONField(allow_null=True),
                                "y": serializers.FloatField(allow_null=True),
                                "series": serializers.CharField(allow_blank=True),
                                "row": serializers.JSONField(allow_null=True),
                                "low": serializers.FloatField(allow_null=True),
                                "q25": serializers.FloatField(allow_null=True),
                                "q75": serializers.FloatField(allow_null=True),
                                "high": serializers.FloatField(allow_null=True),
                            },
                        ),
                        "rows": serializers.IntegerField(),
                        "drawn": serializers.IntegerField(allow_null=True),
                        "left_out": serializers.IntegerField(),
                    },
                    help_text="The numbers behind a chart. One without an axis has a single point",
                ),
                "table": inline_serializer(
                    allow_null=True,
                    fields={
                        "columns": inline_serializer(
                            many=True,
                            fields={
                                "name": serializers.CharField(),
                                "type": serializers.CharField(),
                                "whole": serializers.FloatField(
                                    allow_null=True,
                                    help_text="The total of all rows, for a column that is shown as its share of it",
                                ),
                            },
                        ),
                        "rows": serializers.ListField(child=serializers.ListField(child=serializers.JSONField())),
                        "total": serializers.IntegerField(help_text="All rows, also the ones that are not shown"),
                        "totals": inline_serializer(
                            many=True,
                            fields={
                                "column": serializers.CharField(),
                                "measure": serializers.CharField(),
                                "value": serializers.FloatField(allow_null=True),
                            },
                            help_text="A number for all rows, below its column",
                        ),
                        "subtotals": inline_serializer(
                            many=True,
                            fields={
                                "after": serializers.IntegerField(
                                    help_text="How many of the rows that are shown stand above it"
                                ),
                                "column": serializers.CharField(help_text="The column whose value the rows share"),
                                "totals": inline_serializer(
                                    many=True,
                                    fields={
                                        "column": serializers.CharField(),
                                        "measure": serializers.CharField(),
                                        "value": serializers.FloatField(allow_null=True),
                                    },
                                ),
                            },
                        ),
                    },
                ),
                "error": serializers.CharField(allow_blank=True, help_text="Why it has no numbers"),
            },
        )

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        answer = report_draft_run(project=project_get(slug=project), environment=self.env, **serializer.validated_data)
        # For the audit log, which names what somebody has seen.
        read = dict.fromkeys(name for item in answer["items"] for name in item["datasets"])
        self.kwargs["datasets"] = ", ".join(read)
        data = self.OutputSerializer(answer).data
        return Response(data)
