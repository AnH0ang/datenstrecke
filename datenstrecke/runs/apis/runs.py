from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.pagination import Pagination, get_paginated_response
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.runs.models import NodeExecution, Run
from datenstrecke.runs.selectors.runs import run_get_detail, run_list, run_list_own


class RunListApi(BaseApi):
    """The runs of an environment, newest first, each with how many of its steps are done."""

    scope = Scope.RUN_READ
    pagination_class = Pagination

    class FilterSerializer(serializers.Serializer):
        status = serializers.CharField(default="", allow_blank=True, help_text="One or more, separated by commas")
        starter = serializers.ChoiceField(choices=["person", "trigger"], default="", allow_blank=True)
        node = serializers.CharField(default="", allow_blank=True, help_text="A transform or a dataset")
        trigger = serializers.CharField(default="", allow_blank=True)

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        environment = serializers.CharField()
        commit = serializers.CharField()
        targets = serializers.ListField(child=serializers.CharField())
        params = serializers.DictField()
        run_date = serializers.DateField()
        force = serializers.BooleanField()
        status = serializers.ChoiceField(choices=Run.Status.choices)
        error = serializers.CharField(allow_blank=True)
        trigger = serializers.CharField(allow_blank=True)
        starter = serializers.CharField(source="created_by.label")
        created_at = serializers.DateTimeField()
        started_at = serializers.DateTimeField(allow_null=True)
        finished_at = serializers.DateTimeField(allow_null=True)
        duration = serializers.FloatField(allow_null=True)
        node_count = serializers.IntegerField()
        node_done = serializers.IntegerField()

    def get(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        return get_paginated_response(
            pagination_class=self.pagination_class,
            serializer_class=self.OutputSerializer,
            queryset=run_list(
                project=project_get(slug=project), environment=self.env, filters=filters_serializer.validated_data
            ),
            request=request,
            view=self,
        )


class RunOwnListApi(BaseApi):
    """What the caller has started in any project: the runs that are going on, then the ones that ended last."""

    class OutputSerializer(serializers.Serializer):
        runs = inline_serializer(
            many=True,
            fields={
                "id": serializers.UUIDField(),
                "project": serializers.CharField(source="project.slug"),
                "environment": serializers.CharField(),
                "targets": serializers.ListField(child=serializers.CharField()),
                "status": serializers.ChoiceField(choices=Run.Status.choices),
                "created_at": serializers.DateTimeField(),
                "finished_at": serializers.DateTimeField(allow_null=True),
                "duration": serializers.FloatField(allow_null=True),
            },
        )

    def get(self, request: Request) -> Response:
        runs = run_list_own(user=request.user, token=request.auth)
        data = self.OutputSerializer({"runs": runs}).data
        return Response(data)


class RunGetApi(BaseApi):
    """One run with its steps, checks and approvals, and how long the last build of each step took."""

    scope = Scope.RUN_READ

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        environment = serializers.CharField()
        commit = serializers.CharField()
        targets = serializers.ListField(child=serializers.CharField())
        params = serializers.DictField()
        run_date = serializers.DateField()
        force = serializers.BooleanField()
        status = serializers.ChoiceField(choices=Run.Status.choices)
        error = serializers.CharField(allow_blank=True)
        trigger = serializers.CharField(allow_blank=True)
        starter = serializers.CharField(source="created_by.label")
        created_at = serializers.DateTimeField()
        started_at = serializers.DateTimeField(allow_null=True)
        finished_at = serializers.DateTimeField(allow_null=True)
        duration = serializers.FloatField(allow_null=True)
        nodes = inline_serializer(
            many=True,
            fields={
                "node": serializers.CharField(help_text="A transform, or a dataset that is read from its connection"),
                "type": serializers.CharField(),
                "outputs": serializers.ListField(child=serializers.CharField(), help_text="The datasets of the step"),
                "action": serializers.ChoiceField(choices=["build", "reuse", "inline", "keep"]),
                "reason": serializers.CharField(allow_blank=True),
                "fingerprint": serializers.CharField(),
                "needs": serializers.ListField(child=serializers.CharField()),
                "status": serializers.ChoiceField(choices=NodeExecution.Status.choices),
                "attempts": serializers.IntegerField(),
                "rows": serializers.IntegerField(allow_null=True),
                "peak_memory": serializers.IntegerField(allow_null=True),
                "error": serializers.CharField(allow_blank=True),
                "started_at": serializers.DateTimeField(allow_null=True),
                "finished_at": serializers.DateTimeField(allow_null=True),
                "duration": serializers.FloatField(allow_null=True),
            },
        )
        checks = inline_serializer(
            many=True,
            source="check_results",
            fields={
                "node": serializers.CharField(),
                "index": serializers.IntegerField(),
                "type": serializers.CharField(),
                "label": serializers.CharField(),
                "severity": serializers.ChoiceField(choices=["error", "warn"]),
                "status": serializers.ChoiceField(choices=["passed", "failed", "waiting"]),
                "detail": serializers.CharField(allow_blank=True),
                "value": serializers.FloatField(allow_null=True),
                "fingerprint": serializers.CharField(),
                "run": serializers.UUIDField(source="run_id", allow_null=True),
                "created_at": serializers.DateTimeField(),
            },
        )
        approvals = inline_serializer(
            many=True,
            fields={
                "node": serializers.CharField(),
                "status": serializers.ChoiceField(choices=["waiting", "approved", "rejected", "expired"]),
                "comment": serializers.CharField(allow_blank=True),
                "decided_by": serializers.CharField(source="decider"),
                "decided_at": serializers.DateTimeField(allow_null=True),
                "created_at": serializers.DateTimeField(),
            },
        )
        needs_other = serializers.BooleanField(
            help_text="An approval waits, and the project wants somebody to decide who did not start the run"
        )
        refusal = serializers.CharField(
            allow_blank=True, help_text="If somebody else has to decide: why the caller may not"
        )
        problem = inline_serializer(
            allow_null=True,
            help_text="Only for a failed run in `prod` whose build has not succeeded since",
            fields={
                "assignee_id": serializers.UUIDField(allow_null=True),
                "assignee": serializers.CharField(source="assignee.label", default="", help_text="Who looks after it"),
            },
        )
        usual_durations = serializers.DictField(child=serializers.FloatField(), read_only=True)

    def get(self, request: Request, project: str, run: str) -> Response:
        found = run_get_detail(project=project_get(slug=project), environment=self.env, run=run, user=request.user)
        data = self.OutputSerializer(found).data
        return Response(data)
