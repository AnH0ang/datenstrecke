from typing import Any

from django.http import Http404, StreamingHttpResponse
from drf_spectacular.types import OpenApiTypes
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import ROLES, BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.engine.store import Manifest
from datenstrecke.flows.selectors import lineage_get
from datenstrecke.integrations.store import store_open
from datenstrecke.projects.models import branch_of
from datenstrecke.projects.selectors.projects import definition_get, project_get
from datenstrecke.runs.selectors.checks import check_history
from datenstrecke.runs.selectors.nodes import node_state_list
from datenstrecke.runs.selectors.snapshots import snapshot_current, snapshot_history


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
