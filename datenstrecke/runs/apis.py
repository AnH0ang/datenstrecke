from typing import Any

from django.http import Http404, StreamingHttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors import scope_granted
from datenstrecke.api.base import ROLES, BaseApi
from datenstrecke.api.pagination import Pagination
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
    parameters = [
        OpenApiParameter("status", str, description="One or more, separated by commas"),
        OpenApiParameter("starter", str, enum=["person", "trigger"]),
        OpenApiParameter("node", str, description="A transform or a dataset"),
        OpenApiParameter("trigger", str),
    ]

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
        filters = {key: request.query_params.get(key, "") for key in ("status", "starter", "node", "trigger")}
        return self.page(run_list(project=project_get(slug=project), environment=self.env, **filters))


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
        run = run_create(project=project_get(slug=project), environment=self.env, actor=self.user, **self.read(request))
        return self.answer(run)


class RunGetApi(BaseApi):
    scope = Scope.RUN_READ

    class OutputSerializer(serializers.Serializer):
        class NodeSerializer(serializers.Serializer):
            node = serializers.CharField(help_text="A transform, or a dataset that is read from its connection")
            type = serializers.CharField()
            outputs = serializers.ListField(child=serializers.CharField(), help_text="The datasets of the step")
            action = serializers.ChoiceField(choices=["build", "reuse", "inline", "keep"])
            reason = serializers.CharField(allow_blank=True)
            fingerprint = serializers.CharField()
            needs = serializers.ListField(child=serializers.CharField())
            status = serializers.ChoiceField(choices=NodeExecution.Status.choices)
            attempts = serializers.IntegerField()
            rows = serializers.IntegerField(allow_null=True)
            peak_memory = serializers.IntegerField(allow_null=True)
            error = serializers.CharField(allow_blank=True)
            started_at = serializers.DateTimeField(allow_null=True)
            finished_at = serializers.DateTimeField(allow_null=True)
            duration = serializers.FloatField(allow_null=True)

        class CheckSerializer(serializers.Serializer):
            node = serializers.CharField()
            index = serializers.IntegerField()
            type = serializers.CharField()
            label = serializers.CharField()
            severity = serializers.ChoiceField(choices=["error", "warn"])
            status = serializers.ChoiceField(choices=["passed", "failed", "waiting"])
            detail = serializers.CharField(allow_blank=True)
            value = serializers.FloatField(allow_null=True)
            fingerprint = serializers.CharField()
            run = serializers.UUIDField(source="run_id", allow_null=True)
            created_at = serializers.DateTimeField()

        class ApprovalSerializer(serializers.Serializer):
            node = serializers.CharField()
            status = serializers.ChoiceField(choices=["waiting", "approved", "rejected", "expired"])
            comment = serializers.CharField(allow_blank=True)
            decided_by = serializers.CharField(source="decider")
            decided_at = serializers.DateTimeField(allow_null=True)
            created_at = serializers.DateTimeField()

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
        nodes = NodeSerializer(many=True)
        checks = CheckSerializer(many=True, source="check_results")
        approvals = ApprovalSerializer(many=True)
        usual_durations = serializers.SerializerMethodField()

        def get_usual_durations(self, run: Run) -> dict[str, float]:
            return durations_usual(project=run.project, nodes=[item.node for item in run.nodes.all()])

    def get(self, request: Request, project: str, run: str) -> Response:
        return self.answer(run_get(project=project_get(slug=project), environment=self.env, run=run))


class LogListApi(BaseApi):
    """Log text of one step after a cursor."""

    scope = Scope.RUN_READ
    parameters = [OpenApiParameter("node", str, required=True), OpenApiParameter("after", int)]

    class OutputSerializer(serializers.Serializer):
        text = serializers.CharField(allow_blank=True, trim_whitespace=False)
        cursor = serializers.IntegerField()

    def get(self, request: Request, project: str, run: str) -> Response:
        found = run_get(project=project_get(slug=project), environment=self.env, run=run)
        after = request.query_params.get("after", "0")
        text, cursor = log_list(
            run=found, node=request.query_params.get("node", ""), after=int(after) if after.isdigit() else 0
        )
        return self.answer({"text": text, "cursor": cursor})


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
        return self.answer(run_cancel(run=run_get(project=project_get(slug=project), environment=self.env, run=run)))


class ApprovalDecideApi(BaseApi):
    scope = Scope.RUN_APPROVE

    class InputSerializer(serializers.Serializer):
        approve = serializers.BooleanField()
        comment = serializers.CharField(allow_blank=True, default="", max_length=2000)

    class OutputSerializer(serializers.Serializer):
        node = serializers.CharField()
        status = serializers.CharField()

    def post(self, request: Request, project: str, run: str, node: str) -> Response:
        found = run_get(project=project_get(slug=project), environment=self.env, run=run)
        return self.answer(approval_decide(run=found, node=node, actor=self.user, **self.read(request)))


class InboxListApi(BaseApi):
    """Approvals that wait for the caller, and what is broken in `prod`."""

    class OutputSerializer(serializers.Serializer):
        class ItemSerializer(serializers.Serializer):
            kind = serializers.ChoiceField(choices=["approval", "run", "check"])
            project = serializers.CharField()
            environment = serializers.CharField()
            run = serializers.UUIDField(source="run.id")
            node = serializers.CharField(allow_blank=True)
            text = serializers.CharField()
            created_at = serializers.DateTimeField()
            can_decide = serializers.BooleanField()

        items = ItemSerializer(many=True)

    def get(self, request: Request) -> Response:
        return self.answer({"items": inbox_list(user=self.user)})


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
        values = self.read(request)
        for scope in (Scope.FLOW_RUN, Scope.CONNECTION_USE) if values["build"] else ():
            if not scope_granted(user=self.user, scope=scope, project=project, environment=PROD, token=self.token):
                self.permission_denied(request, message=f"Missing scope {scope}")
        commit, run = branch_publish(project=project_get(slug=project), actor=self.user, **values)
        return self.answer({"commit": commit, "run": run.id if run else None})


class NodeListApi(BaseApi):
    """What an environment holds for every dataset and transform. Whether it is stale comes from the check."""

    scope = Scope.DATASET_READ

    class OutputSerializer(serializers.Serializer):
        class NodeSerializer(serializers.Serializer):
            class SnapshotSerializer(serializers.Serializer):
                fingerprint = serializers.CharField()
                kind = serializers.CharField()
                rows = serializers.IntegerField(allow_null=True)
                size = serializers.IntegerField()
                commit = serializers.CharField(allow_blank=True)
                environment = serializers.CharField()
                run = serializers.UUIDField(source="run_id", allow_null=True)
                built_at = serializers.DateTimeField()
                duration = serializers.FloatField()

            class CheckSerializer(serializers.Serializer):
                node = serializers.CharField()
                index = serializers.IntegerField()
                type = serializers.CharField()
                label = serializers.CharField()
                severity = serializers.ChoiceField(choices=["error", "warn"])
                status = serializers.ChoiceField(choices=["passed", "failed", "waiting"])
                detail = serializers.CharField(allow_blank=True)
                value = serializers.FloatField(allow_null=True)
                fingerprint = serializers.CharField()
                run = serializers.UUIDField(source="run_id", allow_null=True)
                created_at = serializers.DateTimeField()

            node = serializers.CharField()
            role = serializers.ChoiceField(choices=ROLES)
            flow = serializers.CharField()
            type = serializers.CharField(allow_blank=True, help_text="Of the transform, or of what writes the dataset")
            kind = serializers.CharField(allow_blank=True, help_text="Of a dataset: table, model or evaluation")
            description = serializers.CharField(allow_blank=True)
            transform = serializers.CharField(allow_blank=True, help_text="Of a dataset: the transform that writes it")
            outputs = serializers.ListField(child=serializers.CharField(), help_text="Of a transform: what it writes")
            connection = serializers.CharField(allow_blank=True, help_text="Of an external dataset")
            snapshot = SnapshotSerializer(allow_null=True)
            check_status = serializers.ChoiceField(choices=["none", "passed", "warned", "failed", "waiting"])
            checks = CheckSerializer(many=True)
            columns = serializers.ListField(child=serializers.CharField())
            metrics = serializers.DictField(child=serializers.FloatField())
            version = serializers.CharField(help_text="Of a model")
            last_status = serializers.CharField()
            last_error = serializers.CharField()
            last_run = serializers.CharField()
            last_duration = serializers.FloatField(allow_null=True)

        nodes = NodeSerializer(many=True)

    def get(self, request: Request, project: str) -> Response:
        return self.answer({"nodes": node_state_list(project=project_get(slug=project), environment=self.env)})


class NodeGetApi(BaseApi):
    """One dataset: its current snapshot with statistics, its history, its checks and its lineage."""

    scope = Scope.DATASET_READ

    class OutputSerializer(serializers.Serializer):
        class NodeSerializer(serializers.Serializer):
            class SnapshotSerializer(serializers.Serializer):
                fingerprint = serializers.CharField()
                kind = serializers.CharField()
                rows = serializers.IntegerField(allow_null=True)
                size = serializers.IntegerField()
                commit = serializers.CharField(allow_blank=True)
                environment = serializers.CharField()
                run = serializers.UUIDField(source="run_id", allow_null=True)
                built_at = serializers.DateTimeField()
                duration = serializers.FloatField()

            class CheckSerializer(serializers.Serializer):
                node = serializers.CharField()
                index = serializers.IntegerField()
                type = serializers.CharField()
                label = serializers.CharField()
                severity = serializers.ChoiceField(choices=["error", "warn"])
                status = serializers.ChoiceField(choices=["passed", "failed", "waiting"])
                detail = serializers.CharField(allow_blank=True)
                value = serializers.FloatField(allow_null=True)
                fingerprint = serializers.CharField()
                run = serializers.UUIDField(source="run_id", allow_null=True)
                created_at = serializers.DateTimeField()

            node = serializers.CharField()
            role = serializers.ChoiceField(choices=ROLES)
            flow = serializers.CharField()
            type = serializers.CharField(allow_blank=True, help_text="Of the transform, or of what writes the dataset")
            kind = serializers.CharField(allow_blank=True, help_text="Of a dataset: table, model or evaluation")
            description = serializers.CharField(allow_blank=True)
            transform = serializers.CharField(allow_blank=True, help_text="Of a dataset: the transform that writes it")
            outputs = serializers.ListField(child=serializers.CharField(), help_text="Of a transform: what it writes")
            connection = serializers.CharField(allow_blank=True, help_text="Of an external dataset")
            snapshot = SnapshotSerializer(allow_null=True)
            check_status = serializers.ChoiceField(choices=["none", "passed", "warned", "failed", "waiting"])
            checks = CheckSerializer(many=True)
            columns = serializers.ListField(child=serializers.CharField())
            metrics = serializers.DictField(child=serializers.FloatField())
            version = serializers.CharField(help_text="Of a model")
            last_status = serializers.CharField()
            last_error = serializers.CharField()
            last_run = serializers.CharField()
            last_duration = serializers.FloatField(allow_null=True)

        class SnapshotSerializer(serializers.Serializer):
            fingerprint = serializers.CharField()
            kind = serializers.CharField()
            rows = serializers.IntegerField(allow_null=True)
            size = serializers.IntegerField()
            commit = serializers.CharField(allow_blank=True)
            environment = serializers.CharField()
            run = serializers.UUIDField(source="run_id", allow_null=True)
            built_at = serializers.DateTimeField()
            duration = serializers.FloatField()

        class CheckSerializer(serializers.Serializer):
            node = serializers.CharField()
            index = serializers.IntegerField()
            type = serializers.CharField()
            label = serializers.CharField()
            severity = serializers.ChoiceField(choices=["error", "warn"])
            status = serializers.ChoiceField(choices=["passed", "failed", "waiting"])
            detail = serializers.CharField(allow_blank=True)
            value = serializers.FloatField(allow_null=True)
            fingerprint = serializers.CharField()
            run = serializers.UUIDField(source="run_id", allow_null=True)
            created_at = serializers.DateTimeField()

        class ColumnSerializer(serializers.Serializer):
            class BinSerializer(serializers.Serializer):
                label = serializers.CharField()
                count = serializers.IntegerField()

            name = serializers.CharField()
            type = serializers.CharField()
            nulls = serializers.IntegerField()
            distinct = serializers.IntegerField(allow_null=True)
            min = serializers.JSONField(allow_null=True)
            max = serializers.JSONField(allow_null=True)
            mean = serializers.FloatField(allow_null=True)
            histogram = BinSerializer(many=True)

        class PlaceSerializer(serializers.Serializer):
            connection = serializers.CharField()
            target = serializers.CharField(help_text="The path, the table or `query`")
            mode = serializers.CharField(help_text="How a transform writes it")
            written = serializers.BooleanField(help_text="False for a dataset that is only read")

        state = NodeSerializer()
        columns = ColumnSerializer(many=True)
        described = serializers.DictField(child=serializers.CharField(), help_text="Descriptions of columns")
        history = SnapshotSerializer(many=True)
        check_history = CheckSerializer(many=True)
        upstream = serializers.ListField(child=serializers.CharField(), help_text="Datasets it comes from")
        downstream = serializers.ListField(child=serializers.CharField(), help_text="Datasets that come from it")
        place = PlaceSerializer(allow_null=True, help_text="Where an external dataset lives")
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
        return self.answer(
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
        )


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
    parameters = [OpenApiParameter("days", int, description="How far back the history goes. 30 when omitted")]

    class OutputSerializer(serializers.Serializer):
        class CheckSerializer(serializers.Serializer):
            node = serializers.CharField()
            index = serializers.IntegerField()
            type = serializers.CharField()
            label = serializers.CharField()
            severity = serializers.ChoiceField(choices=["error", "warn"])
            status = serializers.ChoiceField(choices=["passed", "failed", "waiting"])
            detail = serializers.CharField(allow_blank=True)
            value = serializers.FloatField(allow_null=True)
            fingerprint = serializers.CharField()
            run = serializers.UUIDField(source="run_id", allow_null=True)
            created_at = serializers.DateTimeField()

        current = CheckSerializer(many=True)
        history = CheckSerializer(many=True)

    def get(self, request: Request, project: str) -> Response:
        found, days = project_get(slug=project), request.query_params.get("days", "30")
        states = node_state_list(project=found, environment=self.env)
        history = check_history(project=found, environment=self.env, days=min(int(days), 365) if days.isdigit() else 30)
        return self.answer({"current": [check for state in states for check in state.checks], "history": history})


class TriggerListApi(BaseApi):
    scope = Scope.FLOW_READ

    class OutputSerializer(serializers.Serializer):
        class TriggerSerializer(serializers.Serializer):
            class LastRunSerializer(serializers.Serializer):
                id = serializers.UUIDField()
                status = serializers.CharField()
                created_at = serializers.DateTimeField()
                finished_at = serializers.DateTimeField(allow_null=True)
                trigger = serializers.CharField()

            name = serializers.CharField()
            cron = serializers.CharField()
            timezone = serializers.CharField()
            build = serializers.ListField(child=serializers.CharField())
            params = serializers.DictField(child=serializers.CharField())
            paused = serializers.BooleanField()
            next_run_at = serializers.DateTimeField(allow_null=True)
            last_run = LastRunSerializer(allow_null=True)

        triggers = TriggerSerializer(many=True)
        online = serializers.BooleanField(help_text="Whether the scheduler could be reached")

    def get(self, request: Request, project: str) -> Response:
        triggers, online = trigger_list(project=project_get(slug=project))
        return self.answer({"triggers": triggers, "online": online})


class TriggerPauseApi(BaseApi):
    scope = Scope.TRIGGER_WRITE

    class InputSerializer(serializers.Serializer):
        paused = serializers.BooleanField()

    class OutputSerializer(serializers.Serializer):
        name = serializers.CharField()
        paused = serializers.BooleanField()

    def post(self, request: Request, project: str, name: str) -> Response:
        return self.answer(trigger_pause(project=project_get(slug=project), name=name, **self.read(request)))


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
        return self.answer(trigger_run(project=project_get(slug=project), name=name, actor=self.user))


class PoolListApi(BaseApi):
    """Pools with their workers. Every form with a pool field needs the names."""

    class OutputSerializer(serializers.Serializer):
        class PoolSerializer(serializers.Serializer):
            class WorkerSerializer(serializers.Serializer):
                identity = serializers.CharField()
                seen_at = serializers.CharField()

            id = serializers.UUIDField()
            name = serializers.CharField()
            description = serializers.CharField(allow_blank=True)
            reachable = serializers.BooleanField()
            workers = WorkerSerializer(many=True)
            running = serializers.IntegerField()

        pools = PoolSerializer(many=True)

    def get(self, request: Request) -> Response:
        return self.answer({"pools": pool_list()})


class PoolSetApi(BaseApi):
    scope = Scope.POOL_WRITE

    class InputSerializer(serializers.Serializer):
        name = serializers.CharField(max_length=64)
        description = serializers.CharField(max_length=200, allow_blank=True, default="")

    class OutputSerializer(serializers.Serializer):
        name = serializers.CharField()
        description = serializers.CharField(allow_blank=True)

    def post(self, request: Request) -> Response:
        return self.answer(pool_set(**self.read(request)))


class PoolDeleteApi(BaseApi):
    scope = Scope.POOL_WRITE

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, pool: str) -> Response:
        pool_delete(pool=get_object_or_404(Pool, id=pool))
        return self.answer({"deleted": True})


class SystemGetApi(BaseApi):
    scope = Scope.INSTANCE_ADMIN

    class OutputSerializer(serializers.Serializer):
        version = serializers.CharField()
        store = serializers.CharField()
        snapshots = serializers.IntegerField()
        bytes = serializers.IntegerField()
        runs = serializers.IntegerField()

    def get(self, request: Request) -> Response:
        return self.answer(system_get())
