import json

from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from rest_framework import serializers

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.scopes import scope_granted
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.flows.services.previews import preview_start
from datenstrecke.projects.models import branch_of
from datenstrecke.projects.selectors.files import code_is_new
from datenstrecke.projects.selectors.projects import project_get

ARROW = "application/vnd.apache.arrow.stream"


class PreviewCreateApi(BaseApi):
    """Rows of a dataset, or of what a transform would write, as an Arrow stream.

    The header `X-Preview` holds what is known about them.
    """

    scope = Scope.DATASET_PREVIEW
    responses = {(200, ARROW): OpenApiTypes.BINARY}

    class InputSerializer(serializers.Serializer):
        """Unsaved text of flows and of the manifest, by path."""

        overrides = serializers.DictField(child=serializers.CharField(trim_whitespace=False), default=dict)
        node = serializers.CharField(help_text="A dataset or a transform")
        output = serializers.CharField(allow_blank=True, default="", help_text="For a transform: the output port")
        ops = serializers.IntegerField(allow_null=True, default=None, min_value=0)
        rows = serializers.IntegerField(default=1000, min_value=1, max_value=10_000)
        limit = serializers.IntegerField(default=100_000, min_value=1, max_value=10_000_000)
        sample = inline_serializer(
            required=False,
            fields={
                "kind": serializers.ChoiceField(choices=["first", "last", "random", "key", "filter"]),
                "by": serializers.CharField(
                    allow_blank=True, default="", help_text="The column of key, or the condition of filter"
                ),
            },
            help_text="Which rows of the inputs to read. The first ones when omitted",
        )
        column = serializers.CharField(
            allow_blank=True,
            default="",
            help_text="Answers with the most frequent values of this column, as `value` and `count`, not with rows",
        )
        violations = serializers.IntegerField(allow_null=True, default=None, min_value=0)
        params = serializers.DictField(default=dict)

    def post(self, request: Request, project: str) -> HttpResponse:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values, found = serializer.validated_data, project_get(slug=project)
        self.kwargs["node"], overrides = values["node"], values.pop("overrides")
        # What nobody has saved yet takes the scope for saving it, because it can ask the connections for anything.
        editor = scope_granted(
            user=request.user, scope=Scope.FLOW_WRITE, project=project, environment="", token=request.auth
        )
        if overrides and not editor:
            self.permission_denied(request, message=f"Missing scope {Scope.FLOW_WRITE}")
        granted = scope_granted(
            user=request.user, scope=Scope.CODE_WRITE, project=project, environment="", token=request.auth
        )
        if not granted and code_is_new(project=found, refs=[branch_of(self.env)], files=overrides):
            self.permission_denied(request, message=f"Missing scope {Scope.CODE_WRITE}")
        answer, data = preview_start(
            project=found,
            environment=self.env,
            overrides=overrides,
            params=values.pop("params"),
            request=dict(values),
        )
        response = HttpResponse(data, content_type=ARROW)
        response["X-Preview"] = json.dumps(answer)
        return response
