from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.runs.models import Run
from datenstrecke.runs.selectors.runs import run_get
from datenstrecke.runs.services.alerts import failure_assign, failure_settle
from datenstrecke.runs.services.runs import run_cancel, run_create


class RunCreateApi(BaseApi):
    """Start a build in an environment. Without targets, it takes everything but what runs only on request."""

    scope = Scope.FLOW_RUN

    class InputSerializer(serializers.Serializer):
        targets = serializers.ListField(child=serializers.CharField(), default=list)
        include = serializers.ListField(
            child=serializers.CharField(), default=list, help_text="What is otherwise run only on request"
        )
        force = serializers.BooleanField(default=False)
        params = serializers.DictField(default=dict)
        run_date = serializers.DateField(allow_null=True, default=None)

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

    def scopes_needed(self, request: Request) -> list[Scope]:
        # A build reads and writes with the credentials of the project's connections.
        return [Scope.FLOW_RUN, Scope.CONNECTION_USE]

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        run = run_create(
            project=project_get(slug=project), environment=self.env, actor=request.user, **serializer.validated_data
        )
        data = self.OutputSerializer(run).data
        return Response(data)


class RunAssignApi(BaseApi):
    """Say who looks after a build that goes on failing in `prod`. It stays theirs until the build succeeds."""

    scope = Scope.FLOW_RUN

    class InputSerializer(serializers.Serializer):
        assignee = serializers.UUIDField(allow_null=True, help_text="Somebody who may see runs of `prod`, or nobody")

    class OutputSerializer(serializers.Serializer):
        assignee_id = serializers.UUIDField(allow_null=True)
        assignee = serializers.CharField(source="assignee.label", default="")

    def post(self, request: Request, project: str, run: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        found = run_get(project=project_get(slug=project), environment=self.env, run=run)
        alert = failure_assign(run=found, actor=request.user, **serializer.validated_data)
        self.audit_target = f"{run} to {alert.assignee.label if alert.assignee else 'nobody'}"
        data = self.OutputSerializer(alert).data
        return Response(data)


class RunSettleApi(BaseApi):
    """Say that a failure in `prod` is done with, although the same build has not succeeded since."""

    scope = Scope.FLOW_RUN

    class OutputSerializer(serializers.Serializer):
        settled = serializers.BooleanField()

    def post(self, request: Request, project: str, run: str) -> Response:
        failure_settle(run=run_get(project=project_get(slug=project), environment=self.env, run=run))
        data = self.OutputSerializer({"settled": True}).data
        return Response(data)


class RunCancelApi(BaseApi):
    """Stop a run that is queued or running. The answer can come before the run has stopped."""

    scope = Scope.RUN_CANCEL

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

    def post(self, request: Request, project: str, run: str) -> Response:
        cancelled = run_cancel(run=run_get(project=project_get(slug=project), environment=self.env, run=run))
        data = self.OutputSerializer(cancelled).data
        return Response(data)
