from dataclasses import replace

from django.http import StreamingHttpResponse
from drf_spectacular.types import OpenApiTypes
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors import scope_granted
from datenstrecke.api.base import ROLES, BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.runs.selectors.datasets import dataset_get
from datenstrecke.runs.selectors.exports import EXPORTS, snapshot_export
from datenstrecke.runs.selectors.nodes import node_state_list
from datenstrecke.runs.selectors.reports import report_shown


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
                "owner": serializers.CharField(allow_blank=True, help_text="Of a dataset: who answers for it"),
                "tags": serializers.ListField(child=serializers.CharField()),
                "trust": serializers.ChoiceField(choices=["certified", "deprecated"], allow_blank=True),
                "instead": serializers.CharField(allow_blank=True, help_text="What to use for a deprecated dataset"),
                "max_age": serializers.CharField(
                    allow_blank=True, help_text="Of a dataset: how old its snapshot in `prod` may get, such as `26h`"
                ),
                "outdated": serializers.BooleanField(help_text="Its snapshot is older than that. Only in `prod`"),
                "transform": serializers.CharField(
                    allow_blank=True, help_text="Of a dataset: the transform that writes it"
                ),
                "outputs": serializers.ListField(
                    child=serializers.CharField(), help_text="Of a transform: what it writes"
                ),
                "connection": serializers.CharField(allow_blank=True, help_text="Of an external dataset"),
                "dataset": serializers.CharField(
                    allow_blank=True, help_text="The dataset of another project that it is, as `PROJECT/DATASET`"
                ),
                "shared_with": serializers.ListField(
                    child=serializers.CharField(), help_text="The projects that may read it. `*` is every project"
                ),
                "origin": inline_serializer(
                    allow_null=True,
                    help_text="The snapshot of the other project, if it is read in place",
                    fields={
                        "fingerprint": serializers.CharField(),
                        "rows": serializers.IntegerField(allow_null=True),
                        "built_at": serializers.DateTimeField(),
                    },
                ),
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
                "owner": serializers.CharField(allow_blank=True, help_text="Of a dataset: who answers for it"),
                "tags": serializers.ListField(child=serializers.CharField()),
                "trust": serializers.ChoiceField(choices=["certified", "deprecated"], allow_blank=True),
                "instead": serializers.CharField(allow_blank=True, help_text="What to use for a deprecated dataset"),
                "max_age": serializers.CharField(
                    allow_blank=True, help_text="Of a dataset: how old its snapshot in `prod` may get, such as `26h`"
                ),
                "outdated": serializers.BooleanField(help_text="Its snapshot is older than that. Only in `prod`"),
                "transform": serializers.CharField(
                    allow_blank=True, help_text="Of a dataset: the transform that writes it"
                ),
                "outputs": serializers.ListField(
                    child=serializers.CharField(), help_text="Of a transform: what it writes"
                ),
                "connection": serializers.CharField(allow_blank=True, help_text="Of an external dataset"),
                "dataset": serializers.CharField(
                    allow_blank=True, help_text="The dataset of another project that it is, as `PROJECT/DATASET`"
                ),
                "shared_with": serializers.ListField(
                    child=serializers.CharField(), help_text="The projects that may read it. `*` is every project"
                ),
                "origin": inline_serializer(
                    allow_null=True,
                    help_text="The snapshot of the other project, if it is read in place",
                    fields={
                        "fingerprint": serializers.CharField(),
                        "rows": serializers.IntegerField(allow_null=True),
                        "built_at": serializers.DateTimeField(),
                    },
                ),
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
                "std": serializers.FloatField(allow_null=True),
                "zeros": serializers.IntegerField(allow_null=True),
                "q05": serializers.FloatField(allow_null=True),
                "q25": serializers.FloatField(allow_null=True),
                "median": serializers.FloatField(allow_null=True),
                "q75": serializers.FloatField(allow_null=True),
                "q95": serializers.FloatField(allow_null=True),
                "outliers": serializers.IntegerField(allow_null=True, help_text="Beyond 1.5 times the middle half"),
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
                "bounds": inline_serializer(
                    help_text="What the value was compared with. Beyond the bounds that warn, a check only warns",
                    fields={
                        "min": serializers.FloatField(allow_null=True),
                        "max": serializers.FloatField(allow_null=True),
                        "warn_min": serializers.FloatField(allow_null=True),
                        "warn_max": serializers.FloatField(allow_null=True),
                    },
                ),
                "fingerprint": serializers.CharField(),
                "run": serializers.UUIDField(source="run_id", allow_null=True),
                "created_at": serializers.DateTimeField(),
            },
        )
        files = inline_serializer(
            allow_null=True,
            help_text="What the build of the snapshot did with the files, for a dataset that reads only changed ones",
            fields={
                "read": serializers.IntegerField(),
                "kept": serializers.IntegerField(help_text="Their rows come from the snapshot before"),
                "gone": serializers.IntegerField(help_text="Files that were there before"),
            },
        )
        upstream = serializers.ListField(child=serializers.CharField(), help_text="Datasets it comes from")
        downstream = serializers.ListField(child=serializers.CharField(), help_text="Datasets that come from it")
        place = inline_serializer(
            allow_null=True,
            help_text="Where an external dataset lives",
            fields={
                "connection": serializers.CharField(allow_blank=True, help_text="Empty for one of another project"),
                "target": serializers.CharField(
                    help_text="The path, the table, `query`, or a dataset of another project"
                ),
                "mode": serializers.CharField(help_text="How a transform writes it"),
                "written": serializers.BooleanField(help_text="False for a dataset that is only read"),
            },
        )
        readers = inline_serializer(
            many=True,
            help_text="Who reads it in other projects, on their `main`",
            fields={
                "project": serializers.CharField(),
                "name": serializers.CharField(help_text="What it is called there"),
            },
        )
        target = serializers.CharField(
            allow_blank=True, help_text="The label column of a model that is trained on it, directly or further down"
        )
        report = serializers.JSONField(allow_null=True)

    def get(self, request: Request, project: str, node: str) -> Response:
        dataset = dataset_get(project=project_get(slug=project), environment=self.env, node=node)
        granted = scope_granted(
            user=request.user, scope=Scope.DATASET_PREVIEW, project=project, environment=self.env, token=request.auth
        )
        dataset = replace(dataset, report=report_shown(report=dataset.report, granted=granted))
        data = self.OutputSerializer(dataset).data
        return Response(data)


class NodeExportApi(BaseApi):
    """Download the current snapshot of a dataset, or an older one, as Parquet, CSV or Excel."""

    scope = Scope.DATASET_EXPORT
    audited = True
    responses = {(200, media): OpenApiTypes.BINARY for media in EXPORTS.values()}

    class FilterSerializer(serializers.Serializer):
        # Not `format`, which Django REST framework reads itself.
        file = serializers.ChoiceField(choices=list(EXPORTS), default="parquet", help_text="The type of the file")
        snapshot = serializers.CharField(
            allow_blank=True, default="", help_text="The fingerprint of an older snapshot. Empty is the current one"
        )

    def get(self, request: Request, project: str, node: str) -> StreamingHttpResponse:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        ending, fingerprint = (filters_serializer.validated_data[name] for name in ("file", "snapshot"))
        chunks = snapshot_export(
            project=project_get(slug=project), environment=self.env, node=node, ending=ending, fingerprint=fingerprint
        )
        response = StreamingHttpResponse(chunks, content_type=EXPORTS[ending])
        name = f"{node}-{fingerprint}" if fingerprint else node
        response["Content-Disposition"] = f'attachment; filename="{name}.{ending}"'
        return response
