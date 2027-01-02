import json

from django.http import HttpResponse, StreamingHttpResponse
from drf_spectacular.types import OpenApiTypes
from rest_framework import serializers

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.explorations.services import exploration_rows, query_export
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.runs.selectors.exports import EXPORTS

ARROW = "application/vnd.apache.arrow.stream"


class QueryRunApi(BaseApi):
    """The first rows of a Polars SQL query over the datasets of a project, as an Arrow stream.

    The header `X-Preview` holds the number of all its rows. A query reads datasets only, and changes nothing.
    """

    scope = Scope.DATASET_PREVIEW
    responses = {(200, ARROW): OpenApiTypes.BINARY}

    class InputSerializer(serializers.Serializer):
        query = serializers.CharField(help_text="One SELECT. A dataset is a table with its name")
        rows = serializers.IntegerField(default=1000, min_value=1, max_value=10_000)

    def post(self, request: Request, project: str) -> HttpResponse:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        answer, data = exploration_rows(
            project=project_get(slug=project), environment=self.env, **serializer.validated_data
        )
        # For the audit log, which names what somebody has seen.
        self.kwargs["datasets"] = ", ".join(answer["datasets"])
        response = HttpResponse(data, content_type=ARROW)
        response["X-Preview"] = json.dumps(answer)
        return response


class QueryExportApi(BaseApi):
    """All rows of a Polars SQL query over the datasets of a project, as a file."""

    scope = Scope.DATASET_EXPORT
    responses = {(200, media): OpenApiTypes.BINARY for media in EXPORTS.values()}

    class InputSerializer(serializers.Serializer):
        query = serializers.CharField(help_text="One SELECT. A dataset is a table with its name")
        file = serializers.ChoiceField(choices=list(EXPORTS), default="parquet", help_text="The type of the file")
        decimal_comma = serializers.BooleanField(
            default=False,
            help_text="Of CSV: 1,5 in the place of 1.5, and semicolons, as Excel reads it in German and most of Europe",
        )

    def post(self, request: Request, project: str) -> StreamingHttpResponse:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        ending = serializer.validated_data["file"]
        answer, chunks = query_export(
            project=project_get(slug=project),
            environment=self.env,
            query=serializer.validated_data["query"],
            ending=ending,
            decimal_comma=serializer.validated_data["decimal_comma"],
        )
        # For the audit log, which names what somebody has seen.
        self.kwargs["datasets"] = ", ".join(answer["datasets"])
        response = StreamingHttpResponse(chunks, content_type=EXPORTS[ending])
        response["Content-Disposition"] = f'attachment; filename="result.{ending}"'
        return response
