import json

from django.utils.translation import gettext
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors import scope_granted
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.models import MAIN
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.reports.selectors import report_for_viewers, report_list
from datenstrecke.reports.services.numbers import report_draft_run, report_run


class ReportListApi(BaseApi):
    """The reports of a branch or commit, without their numbers. What a report shows stands in its file."""

    scope = Scope.FLOW_READ

    class FilterSerializer(serializers.Serializer):
        ref = serializers.CharField(default=MAIN, help_text="Branch or commit")

    class OutputSerializer(serializers.Serializer):
        reports = inline_serializer(
            many=True,
            fields={
                "name": serializers.CharField(),
                "file": serializers.CharField(),
                "title": serializers.CharField(),
                "description": serializers.CharField(allow_blank=True),
                "viewers": serializers.BooleanField(
                    help_text="Whether people who may not see rows see its numbers in prod"
                ),
                "send_to": serializers.ListField(
                    child=serializers.CharField(),
                    help_text="E-mail channels that get it when a build in prod has renewed its data",
                ),
                "items": serializers.IntegerField(),
                "problem": serializers.CharField(allow_blank=True, help_text="The first thing that is wrong with it"),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        reports = report_list(project=project_get(slug=project), **filters_serializer.validated_data)
        data = self.OutputSerializer({"reports": reports}).data
        return Response(data)


class ReportGetApi(BaseApi):
    """The numbers of a report, one answer for each of its items in their order.

    They can show values of single rows, so they need `dataset:preview`. In `prod`, `dataset:read` is enough for a
    report that says so in its file.
    """

    scope = Scope.DATASET_READ
    audited = True

    class FilterSerializer(serializers.Serializer):
        choices = serializers.CharField(
            default="[]",
            help_text="What to choose in the filters of the report, as a JSON list. Each entry has a column, and "
            "either values, or the ends low and high: "
            """[{"column": "district", "values": ["north"]}, {"column": "day", "low": "2026-01-01"}]""",
        )

        def validate_choices(self, value: str) -> list[dict]:
            try:
                data = json.loads(value)
            except ValueError as error:
                raise serializers.ValidationError(gettext("This is no JSON")) from error
            serializer = inline_serializer(
                many=True,
                data=data,
                fields={
                    "column": serializers.CharField(trim_whitespace=False),
                    "values": serializers.ListField(
                        child=serializers.CharField(allow_blank=True, trim_whitespace=False), default=list
                    ),
                    "low": serializers.CharField(allow_blank=True, default=""),
                    "high": serializers.CharField(allow_blank=True, default=""),
                },
            )
            serializer.is_valid(raise_exception=True)
            return serializer.validated_data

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
                "unfiltered": serializers.ListField(
                    child=serializers.CharField(),
                    help_text="The columns that were filtered by, and that it doesn't have",
                ),
                "error": serializers.CharField(allow_blank=True, help_text="Why it has no numbers"),
            },
        )
        filters = inline_serializer(
            many=True,
            fields={
                "column": serializers.CharField(),
                "label": serializers.CharField(),
                "kind": serializers.ChoiceField(choices=["choice", "number", "time"]),
                "values": serializers.ListField(
                    child=serializers.CharField(allow_blank=True), help_text="What there is to choose from"
                ),
                "more": serializers.BooleanField(help_text="Whether the column has more values than are listed"),
                "low": serializers.CharField(allow_blank=True, help_text="The lowest number, or the first day"),
                "high": serializers.CharField(allow_blank=True, help_text="The highest number, or the last day"),
                "error": serializers.CharField(allow_blank=True, help_text="Why nobody can filter by it"),
            },
            help_text="What readers can filter the report by",
        )

    def get(self, request: Request, project: str, report: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        found = project_get(slug=project)
        granted = scope_granted(
            user=request.user,
            scope=Scope.DATASET_PREVIEW,
            project=project,
            environment=self.env,
            token=request.auth,
        )
        if not granted and not report_for_viewers(project=found, environment=self.env, name=report):
            self.permission_denied(request, message=f"Missing scope {Scope.DATASET_PREVIEW}")
        answer = report_run(project=found, environment=self.env, name=report, **filters_serializer.validated_data)
        # For the audit log, which names what somebody has seen.
        read = dict.fromkeys(name for item in answer["items"] for name in item["datasets"])
        self.kwargs["datasets"] = ", ".join(read)
        data = self.OutputSerializer(answer).data
        return Response(data)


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
