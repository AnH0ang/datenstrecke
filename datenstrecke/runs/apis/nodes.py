from django.http import StreamingHttpResponse
from drf_spectacular.types import OpenApiTypes
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import ROLES, BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.runs.selectors.exports import EXPORTS, snapshot_export
from datenstrecke.runs.selectors.nodes import node_state_list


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
        decimal_comma = serializers.BooleanField(
            default=False,
            help_text="Of CSV: 1,5 in the place of 1.5, and semicolons, as Excel reads it in German and most of Europe",
        )

    def get(self, request: Request, project: str, node: str) -> StreamingHttpResponse:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        ending, fingerprint = (filters_serializer.validated_data[name] for name in ("file", "snapshot"))
        chunks = snapshot_export(
            project=project_get(slug=project),
            environment=self.env,
            node=node,
            ending=ending,
            fingerprint=fingerprint,
            decimal_comma=filters_serializer.validated_data["decimal_comma"],
        )
        response = StreamingHttpResponse(chunks, content_type=EXPORTS[ending])
        name = f"{node}-{fingerprint}" if fingerprint else node
        response["Content-Disposition"] = f'attachment; filename="{name}.{ending}"'
        return response
