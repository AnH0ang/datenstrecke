import json

from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.scopes import scope_granted
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.explorations.selectors import data_change_list
from datenstrecke.explorations.services import comparison_run, differences_run
from datenstrecke.projects.models import PROD
from datenstrecke.projects.selectors.projects import project_get

ARROW = "application/vnd.apache.arrow.stream"


class DataChangeListApi(BaseApi):
    """The tables of an environment whose current snapshot is another one than in `prod`.

    It takes the scope in both environments. The rows are not compared here, only the schemas.
    """

    scope = Scope.DATASET_READ

    class OutputSerializer(serializers.Serializer):
        changes = inline_serializer(
            many=True,
            fields={
                "node": serializers.CharField(),
                "before": inline_serializer(
                    allow_null=True,
                    help_text="The snapshot of `prod`. null for a table that is new",
                    fields={
                        "fingerprint": serializers.CharField(),
                        "rows": serializers.IntegerField(allow_null=True),
                        "built_at": serializers.DateTimeField(),
                    },
                ),
                "after": inline_serializer(
                    fields={
                        "fingerprint": serializers.CharField(),
                        "rows": serializers.IntegerField(allow_null=True),
                        "built_at": serializers.DateTimeField(),
                    },
                ),
                "columns": inline_serializer(
                    many=True,
                    help_text="Columns that are new, gone or of another type",
                    fields={
                        "name": serializers.CharField(),
                        "before": serializers.CharField(allow_blank=True, help_text="Its type. Empty if it is new"),
                        "after": serializers.CharField(allow_blank=True, help_text="Its type. Empty if it is gone"),
                    },
                ),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        if not scope_granted(
            user=request.user, scope=Scope.DATASET_READ, project=project, environment=PROD, token=request.auth
        ):
            self.permission_denied(request, message=f"Missing scope {Scope.DATASET_READ} in {PROD}")

        changes = data_change_list(project=project_get(slug=project), environment=self.env)
        data = self.OutputSerializer({"changes": changes}).data
        return Response(data)


class ComparisonCreateApi(BaseApi):
    """What is different between two snapshots of a table: rows by a key, the schema, and the statistics of both."""

    scope = Scope.DATASET_READ
    audited = False

    class InputSerializer(serializers.Serializer):
        before = serializers.CharField(help_text="The fingerprint of the older snapshot")
        after = serializers.CharField(help_text="The fingerprint of the newer one")
        against = serializers.CharField(
            default="", allow_blank=True, help_text="The environment of `before`. Empty is the same one"
        )
        keys = serializers.ListField(
            child=serializers.CharField(trim_whitespace=False),
            allow_null=True,
            default=None,
            help_text="The columns that name a row. null finds them, and an empty list compares no rows",
        )
        tolerance = serializers.FloatField(
            default=0, min_value=0, help_text="How far apart floating-point numbers may be and still count as equal"
        )

    class OutputSerializer(serializers.Serializer):
        before = serializers.IntegerField(help_text="Rows of the older snapshot")
        after = serializers.IntegerField(help_text="Rows of the newer one")
        rows = inline_serializer(
            allow_null=True,
            help_text="null if nothing names a row",
            fields={
                "keys": serializers.ListField(child=serializers.CharField()),
                "both": serializers.IntegerField(help_text="Rows whose key is in both snapshots"),
                "added": serializers.IntegerField(),
                "removed": serializers.IntegerField(),
                "changed": serializers.IntegerField(help_text="Rows of both with another value in any column"),
            },
        )
        columns = inline_serializer(
            many=True,
            fields={
                "name": serializers.CharField(),
                "before": inline_serializer(
                    allow_null=True,
                    help_text="Its statistics. null if it is new",
                    fields={
                        "type": serializers.CharField(),
                        "nulls": serializers.IntegerField(),
                        "distinct": serializers.IntegerField(allow_null=True),
                        "min": serializers.JSONField(allow_null=True),
                        "max": serializers.JSONField(allow_null=True),
                        "mean": serializers.FloatField(allow_null=True),
                        "std": serializers.FloatField(allow_null=True),
                        "median": serializers.FloatField(allow_null=True),
                    },
                ),
                "after": inline_serializer(
                    allow_null=True,
                    help_text="Its statistics. null if it is gone",
                    fields={
                        "type": serializers.CharField(),
                        "nulls": serializers.IntegerField(),
                        "distinct": serializers.IntegerField(allow_null=True),
                        "min": serializers.JSONField(allow_null=True),
                        "max": serializers.JSONField(allow_null=True),
                        "mean": serializers.FloatField(allow_null=True),
                        "std": serializers.FloatField(allow_null=True),
                        "median": serializers.FloatField(allow_null=True),
                    },
                ),
                "differ": serializers.IntegerField(
                    allow_null=True,
                    help_text="Rows of both snapshots in which it has another value. null for a key, and for what "
                    "cannot be compared",
                ),
            },
        )

    def post(self, request: Request, project: str, node: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        against = values.pop("against") or self.env
        if not scope_granted(
            user=request.user, scope=Scope.DATASET_READ, project=project, environment=against, token=request.auth
        ):
            self.permission_denied(request, message=f"Missing scope {Scope.DATASET_READ} in {against}")
        comparison = comparison_run(
            project=project_get(slug=project), environment=self.env, against=against, node=node, **values
        )
        data = self.OutputSerializer(comparison).data
        return Response(data)


class DifferenceListApi(BaseApi):
    """One page of the rows that are different between two snapshots of a table, by their key, as an Arrow stream.

    A changed row has its new values under the names of the columns, and the old ones under the same names with
    `__before`. The list `__differs` names the columns that are not the same. How many rows there are is in the
    comparison.
    """

    scope = Scope.DATASET_PREVIEW
    responses = {(200, ARROW): OpenApiTypes.BINARY}

    class InputSerializer(serializers.Serializer):
        before = serializers.CharField(help_text="The fingerprint of the older snapshot")
        after = serializers.CharField(help_text="The fingerprint of the newer one")
        against = serializers.CharField(
            default="", allow_blank=True, help_text="The environment of `before`. Empty is the same one"
        )
        keys = serializers.ListField(
            child=serializers.CharField(trim_whitespace=False),
            allow_null=True,
            default=None,
            help_text="The columns that name a row. null finds them",
        )
        tolerance = serializers.FloatField(
            default=0, min_value=0, help_text="How far apart floating-point numbers may be and still count as equal"
        )
        kind = serializers.ChoiceField(choices=["added", "removed", "changed"], default="changed")
        column = serializers.CharField(
            allow_blank=True,
            default="",
            trim_whitespace=False,
            help_text="Of changed rows: only the ones in which this column has another value",
        )
        offset = serializers.IntegerField(default=0, min_value=0)
        limit = serializers.IntegerField(default=100, min_value=1, max_value=10_000)

    def post(self, request: Request, project: str, node: str) -> HttpResponse:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        against = values.pop("against") or self.env
        if not scope_granted(
            user=request.user, scope=Scope.DATASET_PREVIEW, project=project, environment=against, token=request.auth
        ):
            self.permission_denied(request, message=f"Missing scope {Scope.DATASET_PREVIEW} in {against}")
        answer, data = differences_run(
            project=project_get(slug=project), environment=self.env, against=against, node=node, **values
        )
        # For the audit log, because some of these rows are of another environment.
        self.kwargs["compared"] = f"{values['before']}@{against}"
        response = HttpResponse(data, content_type=ARROW)
        response["X-Preview"] = json.dumps(answer)
        return response
