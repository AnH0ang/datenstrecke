import json

from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from rest_framework import serializers

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.explorations.services import exploration_rows
from datenstrecke.projects.selectors.projects import project_get

ARROW = "application/vnd.apache.arrow.stream"
OPS = ["eq", "ne", "lt", "le", "gt", "ge", "contains", "starts_with", "null", "not_null"]


class RowListApi(BaseApi):
    """One page of the rows of a dataset, filtered and sorted over all of them, as an Arrow stream.

    The header `X-Preview` holds the number of rows that fit the filters.
    """

    scope = Scope.DATASET_PREVIEW
    responses = {(200, ARROW): OpenApiTypes.BINARY}

    class InputSerializer(serializers.Serializer):
        filters = inline_serializer(
            many=True,
            default=list,
            fields={
                "column": serializers.CharField(trim_whitespace=False),
                "op": serializers.ChoiceField(choices=OPS),
                "value": serializers.CharField(
                    allow_blank=True, default="", trim_whitespace=False, help_text="Read by the type of the column"
                ),
            },
        )
        sort = serializers.CharField(allow_blank=True, default="", trim_whitespace=False, help_text="A column")
        descending = serializers.BooleanField(default=False)
        offset = serializers.IntegerField(default=0, min_value=0)
        rows = serializers.IntegerField(default=1000, min_value=1, max_value=10_000)
        snapshot = serializers.CharField(
            allow_blank=True, default="", help_text="The fingerprint of an older snapshot. Empty is the current one"
        )

    def post(self, request: Request, project: str, node: str) -> HttpResponse:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        answer, data = exploration_rows(
            project=project_get(slug=project), environment=self.env, node=node, **serializer.validated_data
        )
        response = HttpResponse(data, content_type=ARROW)
        response["X-Preview"] = json.dumps(answer)
        return response
