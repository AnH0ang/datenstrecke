from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.scopes import scope_granted
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.flows.services.previews import profile_run
from datenstrecke.projects.models import branch_of
from datenstrecke.projects.selectors.files import code_is_new
from datenstrecke.projects.selectors.projects import project_get


class ProfileRunApi(BaseApi):
    """What the columns of a preview hold, and the steps that fit them. It takes what the preview takes."""

    scope = Scope.DATASET_PREVIEW

    class InputSerializer(serializers.Serializer):
        """Unsaved text of flows and of the manifest, by path."""

        overrides = serializers.DictField(child=serializers.CharField(trim_whitespace=False), default=dict)
        node = serializers.CharField(help_text="A dataset or a transform")
        output = serializers.CharField(allow_blank=True, default="", help_text="For a transform: the output port")
        ops = serializers.IntegerField(allow_null=True, default=None, min_value=0)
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
        params = serializers.DictField(default=dict)

    class OutputSerializer(serializers.Serializer):
        rows = serializers.IntegerField(help_text="How many rows were looked at")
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
                "suggestions": inline_serializer(
                    many=True,
                    fields={
                        "title": serializers.CharField(),
                        "reason": serializers.CharField(help_text="What was found in the column"),
                        "op": serializers.DictField(help_text="An entry for the ops of a query transform"),
                    },
                ),
            },
        )

    def post(self, request: Request, project: str) -> Response:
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
        result = profile_run(
            project=found,
            environment=self.env,
            overrides=overrides,
            params=values.pop("params"),
            request=dict(values),
        )
        data = self.OutputSerializer(result).data
        return Response(data)
