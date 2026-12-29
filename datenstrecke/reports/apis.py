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
from datenstrecke.reports.services.numbers import report_run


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

    def get(self, request: Request, project: str, report: str) -> Response:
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
        answer = report_run(project=found, environment=self.env, name=report)
        # For the audit log, which names what somebody has seen.
        read = dict.fromkeys(name for item in answer["items"] for name in item["datasets"])
        self.kwargs["datasets"] = ", ".join(read)
        data = self.OutputSerializer(answer).data
        return Response(data)
