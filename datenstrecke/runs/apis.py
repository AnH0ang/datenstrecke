from typing import Any

from django.http import Http404, StreamingHttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors import scope_granted
from datenstrecke.api.base import ROLES, BaseApi
from datenstrecke.api.pagination import Pagination, get_paginated_response
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.store import Manifest
from datenstrecke.flows.selectors import lineage_get
from datenstrecke.integrations.store import store_open
from datenstrecke.projects.models import PROD, branch_of
from datenstrecke.projects.selectors import definition_get, project_get
from datenstrecke.runs.models import NodeExecution, Pool, Run
from datenstrecke.runs.selectors import (
    check_history,
    durations_usual,
    inbox_list,
    log_list,
    node_state_list,
    pool_list,
    run_get,
    run_list,
    snapshot_current,
    snapshot_history,
    system_get,
    trigger_list,
)
from datenstrecke.runs.services.approvals import approval_decide
from datenstrecke.runs.services.pools import pool_delete, pool_set
from datenstrecke.runs.services.publishing import branch_publish
from datenstrecke.runs.services.runs import run_cancel, run_create
from datenstrecke.runs.services.triggers import trigger_pause, trigger_run


class RunListApi(BaseApi):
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
                project=project_get(slug=project), environment=self.env, **filters_serializer.validated_data
            ),
            request=request,
            view=self,
        )


class RunCreateApi(BaseApi):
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


class RunGetApi(BaseApi):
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
        usual_durations = serializers.SerializerMethodField()

        def get_usual_durations(self, run: Run) -> dict[str, float]:
            return durations_usual(project=run.project, nodes=[item.node for item in run.nodes.all()])

    def get(self, request: Request, project: str, run: str) -> Response:
        found = run_get(project=project_get(slug=project), environment=self.env, run=run)
        data = self.OutputSerializer(found).data
        return Response(data)


class LogListApi(BaseApi):
    """Log text of one step after a cursor."""

    scope = Scope.RUN_READ

    class FilterSerializer(serializers.Serializer):
        node = serializers.CharField()
        after = serializers.IntegerField(default=0, min_value=0)

    class OutputSerializer(serializers.Serializer):
        text = serializers.CharField(allow_blank=True, trim_whitespace=False)
        cursor = serializers.IntegerField()

    def get(self, request: Request, project: str, run: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        found = run_get(project=project_get(slug=project), environment=self.env, run=run)
        text, cursor = log_list(run=found, **filters_serializer.validated_data)
        data = self.OutputSerializer({"text": text, "cursor": cursor}).data
        return Response(data)


class RunCancelApi(BaseApi):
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


class ApprovalDecideApi(BaseApi):
    scope = Scope.RUN_APPROVE

    class InputSerializer(serializers.Serializer):
        approve = serializers.BooleanField()
        comment = serializers.CharField(allow_blank=True, default="", max_length=2000)

    class OutputSerializer(serializers.Serializer):
        node = serializers.CharField()
        status = serializers.CharField()

    def post(self, request: Request, project: str, run: str, node: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        found = run_get(project=project_get(slug=project), environment=self.env, run=run)
        approval = approval_decide(run=found, node=node, actor=request.user, **serializer.validated_data)
        data = self.OutputSerializer(approval).data
        return Response(data)


class InboxListApi(BaseApi):
    """Approvals that wait for the caller, and what is broken in `prod`."""

    class OutputSerializer(serializers.Serializer):
        items = inline_serializer(
            many=True,
            fields={
                "kind": serializers.ChoiceField(choices=["approval", "run", "check"]),
                "project": serializers.CharField(),
                "environment": serializers.CharField(),
                "run": serializers.UUIDField(source="run.id"),
                "node": serializers.CharField(allow_blank=True),
                "text": serializers.CharField(),
                "created_at": serializers.DateTimeField(),
                "can_decide": serializers.BooleanField(),
            },
        )

    def get(self, request: Request) -> Response:
        data = self.OutputSerializer({"items": inbox_list(user=request.user)}).data
        return Response(data)


class BranchPublishApi(BaseApi):
    """Merge a branch into `main`, after its check passes with the connections of `prod`."""

    scope = Scope.FLOW_PUBLISH

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        build = serializers.BooleanField(default=False, help_text="Build prod afterwards")

    class OutputSerializer(serializers.Serializer):
        commit = serializers.CharField()
        run = serializers.UUIDField(allow_null=True)

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        for scope in (Scope.FLOW_RUN, Scope.CONNECTION_USE) if values["build"] else ():
            if not scope_granted(user=request.user, scope=scope, project=project, environment=PROD, token=request.auth):
                self.permission_denied(request, message=f"Missing scope {scope}")
        commit, run = branch_publish(project=project_get(slug=project), actor=request.user, **values)
        data = self.OutputSerializer({"commit": commit, "run": run.id if run else None}).data
        return Response(data)


class NodeListApi(BaseApi):
    """What an environment holds for every dataset and transform. Whether it is stale comes from the check."""

    scope = Scope.DATASET_READ

    class OutputSerializer(serializers.Serializer):
        nodes = inline_serializer(
            many=True,
            fields={
                "node": serializers.CharField(),
                "role": serializers.ChoiceField(choices=ROLES),
                "flow": serializers.CharField(),
                "type": serializers.CharField(
                    allow_blank=True, help_text="Of the transform, or of what writes the dataset"
                ),
                "kind": serializers.CharField(allow_blank=True, help_text="Of a dataset: table, model or evaluation"),
                "description": serializers.CharField(allow_blank=True),
                "transform": serializers.CharField(
                    allow_blank=True, help_text="Of a dataset: the transform that writes it"
                ),
                "outputs": serializers.ListField(
                    child=serializers.CharField(), help_text="Of a transform: what it writes"
                ),
                "connection": serializers.CharField(allow_blank=True, help_text="Of an external dataset"),
                "snapshot": inline_serializer(
                    allow_null=True,
                    fields={
                        "fingerprint": serializers.CharField(),
                        "kind": serializers.CharField(),
                        "rows": serializers.IntegerField(allow_null=True),
                        "size": serializers.IntegerField(),
                        "commit": serializers.CharField(allow_blank=True),
                        "environment": serializers.CharField(),
                        "run": serializers.UUIDField(source="run_id", allow_null=True),
                        "built_at": serializers.DateTimeField(),
                        "duration": serializers.FloatField(),
                    },
                ),
                "check_status": serializers.ChoiceField(choices=["none", "passed", "warned", "failed", "waiting"]),
                "checks": inline_serializer(
                    many=True,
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
                ),
                "columns": serializers.ListField(child=serializers.CharField()),
                "metrics": serializers.DictField(child=serializers.FloatField()),
                "version": serializers.CharField(help_text="Of a model"),
                "last_status": serializers.CharField(),
                "last_error": serializers.CharField(),
                "last_run": serializers.CharField(),
                "last_duration": serializers.FloatField(allow_null=True),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        data = self.OutputSerializer(
            {"nodes": node_state_list(project=project_get(slug=project), environment=self.env)}
        ).data
        return Response(data)


class NodeGetApi(BaseApi):
    """One dataset: its current snapshot with statistics, its history, its checks and its lineage."""

    scope = Scope.DATASET_READ

    class OutputSerializer(serializers.Serializer):
        state = inline_serializer(
            fields={
                "node": serializers.CharField(),
                "role": serializers.ChoiceField(choices=ROLES),
                "flow": serializers.CharField(),
                "type": serializers.CharField(
                    allow_blank=True, help_text="Of the transform, or of what writes the dataset"
                ),
                "kind": serializers.CharField(allow_blank=True, help_text="Of a dataset: table, model or evaluation"),
                "description": serializers.CharField(allow_blank=True),
                "transform": serializers.CharField(
                    allow_blank=True, help_text="Of a dataset: the transform that writes it"
                ),
                "outputs": serializers.ListField(
                    child=serializers.CharField(), help_text="Of a transform: what it writes"
                ),
                "connection": serializers.CharField(allow_blank=True, help_text="Of an external dataset"),
                "snapshot": inline_serializer(
                    allow_null=True,
                    fields={
                        "fingerprint": serializers.CharField(),
                        "kind": serializers.CharField(),
                        "rows": serializers.IntegerField(allow_null=True),
                        "size": serializers.IntegerField(),
                        "commit": serializers.CharField(allow_blank=True),
                        "environment": serializers.CharField(),
                        "run": serializers.UUIDField(source="run_id", allow_null=True),
                        "built_at": serializers.DateTimeField(),
                        "duration": serializers.FloatField(),
                    },
                ),
                "check_status": serializers.ChoiceField(choices=["none", "passed", "warned", "failed", "waiting"]),
                "checks": inline_serializer(
                    many=True,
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
                ),
                "columns": serializers.ListField(child=serializers.CharField()),
                "metrics": serializers.DictField(child=serializers.FloatField()),
                "version": serializers.CharField(help_text="Of a model"),
                "last_status": serializers.CharField(),
                "last_error": serializers.CharField(),
                "last_run": serializers.CharField(),
                "last_duration": serializers.FloatField(allow_null=True),
            }
        )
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
                "histogram": inline_serializer(
                    many=True,
                    fields={
                        "label": serializers.CharField(),
                        "count": serializers.IntegerField(),
                    },
                ),
            },
        )
        described = serializers.DictField(child=serializers.CharField(), help_text="Descriptions of columns")
        history = inline_serializer(
            many=True,
            fields={
                "fingerprint": serializers.CharField(),
                "kind": serializers.CharField(),
                "rows": serializers.IntegerField(allow_null=True),
                "size": serializers.IntegerField(),
                "commit": serializers.CharField(allow_blank=True),
                "environment": serializers.CharField(),
                "run": serializers.UUIDField(source="run_id", allow_null=True),
                "built_at": serializers.DateTimeField(),
                "duration": serializers.FloatField(),
            },
        )
        check_history = inline_serializer(
            many=True,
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
        upstream = serializers.ListField(child=serializers.CharField(), help_text="Datasets it comes from")
        downstream = serializers.ListField(child=serializers.CharField(), help_text="Datasets that come from it")
        place = inline_serializer(
            allow_null=True,
            help_text="Where an external dataset lives",
            fields={
                "connection": serializers.CharField(),
                "target": serializers.CharField(help_text="The path, the table or `query`"),
                "mode": serializers.CharField(help_text="How a transform writes it"),
                "written": serializers.BooleanField(help_text="False for a dataset that is only read"),
            },
        )
        report = serializers.JSONField(allow_null=True)

    def get(self, request: Request, project: str, node: str) -> Response:
        found = project_get(slug=project)
        definition = definition_get(project=found, ref=branch_of(self.env))
        states = node_state_list(project=found, environment=self.env, definition=definition)
        state = next((item for item in states if item.node == node and item.role == "dataset"), None)
        if state is None:
            raise Http404
        manifest = Manifest.model_validate(state.snapshot.manifest) if state.snapshot else None
        dataset = definition.datasets[node]
        place = {
            "connection": dataset.connection,
            "target": dataset.path or dataset.table or "query",
            "mode": dataset.mode,
            "written": node in definition.origins,
        }
        data = self.OutputSerializer(
            {
                "state": state,
                "columns": manifest.output.columns if manifest and manifest.output else [],
                "described": dataset.columns,
                "history": snapshot_history(project=found, environment=self.env, node=node)[:50],
                "check_history": check_history(project=found, environment=self.env, node=node),
                **lineage_get(definition=definition, node=node),
                "place": place if dataset.external else None,
                "report": manifest.report.model_dump() if manifest and manifest.report else None,
            }
        ).data
        return Response(data)


class NodeExportApi(BaseApi):
    """Download the current snapshot of a dataset as Parquet."""

    scope = Scope.DATASET_EXPORT
    audited = True
    responses = {(200, "application/vnd.apache.parquet"): OpenApiTypes.BINARY}

    def get(self, request: Request, project: str, node: str) -> StreamingHttpResponse:
        found = project_get(slug=project)
        snapshot = snapshot_current(project=found, environment=self.env, node=node)
        if snapshot is None or not snapshot.manifest.get("output"):
            raise ApplicationError(f"{node} has no rows in {self.env}", code="no_snapshot")
        store = store_open(project)
        path = f"{store.folder(node, snapshot.fingerprint)}/{snapshot.manifest['output']['file']}"

        def chunks() -> Any:
            with store.files.open(path, "rb") as file:
                while chunk := file.read(1024 * 1024):
                    yield chunk

        response = StreamingHttpResponse(chunks(), content_type="application/vnd.apache.parquet")
        response["Content-Disposition"] = f'attachment; filename="{node}.parquet"'
        return response


class CheckListApi(BaseApi):
    """The current result of every check, and the results of the last days."""

    scope = Scope.DATASET_READ

    class FilterSerializer(serializers.Serializer):
        days = serializers.IntegerField(
            default=30, min_value=1, max_value=365, help_text="How far back the history goes"
        )

    class OutputSerializer(serializers.Serializer):
        current = inline_serializer(
            many=True,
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
        history = inline_serializer(
            many=True,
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

    def get(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        found = project_get(slug=project)
        states = node_state_list(project=found, environment=self.env)
        history = check_history(project=found, environment=self.env, **filters_serializer.validated_data)
        data = self.OutputSerializer(
            {"current": [check for state in states for check in state.checks], "history": history}
        ).data
        return Response(data)


class TriggerListApi(BaseApi):
    scope = Scope.FLOW_READ

    class OutputSerializer(serializers.Serializer):
        triggers = inline_serializer(
            many=True,
            fields={
                "name": serializers.CharField(),
                "cron": serializers.CharField(),
                "timezone": serializers.CharField(),
                "build": serializers.ListField(child=serializers.CharField()),
                "params": serializers.DictField(child=serializers.CharField()),
                "paused": serializers.BooleanField(),
                "next_run_at": serializers.DateTimeField(allow_null=True),
                "last_run": inline_serializer(
                    allow_null=True,
                    fields={
                        "id": serializers.UUIDField(),
                        "status": serializers.CharField(),
                        "created_at": serializers.DateTimeField(),
                        "finished_at": serializers.DateTimeField(allow_null=True),
                        "trigger": serializers.CharField(),
                    },
                ),
            },
        )
        online = serializers.BooleanField(help_text="Whether the scheduler could be reached")

    def get(self, request: Request, project: str) -> Response:
        triggers, online = trigger_list(project=project_get(slug=project))
        data = self.OutputSerializer({"triggers": triggers, "online": online}).data
        return Response(data)


class TriggerPauseApi(BaseApi):
    scope = Scope.TRIGGER_WRITE

    class InputSerializer(serializers.Serializer):
        paused = serializers.BooleanField()

    class OutputSerializer(serializers.Serializer):
        name = serializers.CharField()
        paused = serializers.BooleanField()

    def post(self, request: Request, project: str, name: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        trigger = trigger_pause(project=project_get(slug=project), name=name, **serializer.validated_data)
        data = self.OutputSerializer(trigger).data
        return Response(data)


class TriggerRunApi(BaseApi):
    """Start what a trigger starts, now and as the caller."""

    scope = Scope.FLOW_RUN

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

    def post(self, request: Request, project: str, name: str) -> Response:
        run = trigger_run(project=project_get(slug=project), name=name, actor=request.user)
        data = self.OutputSerializer(run).data
        return Response(data)


class PoolListApi(BaseApi):
    """Pools with their workers. Every form with a pool field needs the names."""

    class OutputSerializer(serializers.Serializer):
        pools = inline_serializer(
            many=True,
            fields={
                "id": serializers.UUIDField(),
                "name": serializers.CharField(),
                "description": serializers.CharField(allow_blank=True),
                "reachable": serializers.BooleanField(),
                "workers": inline_serializer(
                    many=True,
                    fields={
                        "identity": serializers.CharField(),
                        "seen_at": serializers.CharField(),
                    },
                ),
                "running": serializers.IntegerField(),
            },
        )

    def get(self, request: Request) -> Response:
        data = self.OutputSerializer({"pools": pool_list()}).data
        return Response(data)


class PoolSetApi(BaseApi):
    scope = Scope.POOL_WRITE

    class InputSerializer(serializers.Serializer):
        name = serializers.CharField(max_length=64)
        description = serializers.CharField(max_length=200, allow_blank=True, default="")

    class OutputSerializer(serializers.Serializer):
        name = serializers.CharField()
        description = serializers.CharField(allow_blank=True)

    def post(self, request: Request) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        pool = pool_set(**serializer.validated_data)
        data = self.OutputSerializer(pool).data
        return Response(data)


class PoolDeleteApi(BaseApi):
    scope = Scope.POOL_WRITE

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, pool: str) -> Response:
        pool_delete(pool=get_object_or_404(Pool, id=pool))
        data = self.OutputSerializer({"deleted": True}).data
        return Response(data)


class SystemGetApi(BaseApi):
    scope = Scope.INSTANCE_ADMIN

    class OutputSerializer(serializers.Serializer):
        version = serializers.CharField()
        store = serializers.CharField()
        snapshots = serializers.IntegerField()
        bytes = serializers.IntegerField()
        runs = serializers.IntegerField()

    def get(self, request: Request) -> Response:
        system = system_get()
        data = self.OutputSerializer(system).data
        return Response(data)
