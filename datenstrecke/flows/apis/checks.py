from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.scopes import scope_granted
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.flows.services.checks import check_run
from datenstrecke.projects.models import branch_of
from datenstrecke.projects.selectors.files import code_is_new
from datenstrecke.projects.selectors.projects import project_get


class CheckRunApi(BaseApi):
    """Diagnostics, derived schemas and the state of every step, for the files as they are being edited."""

    scope = Scope.DATASET_READ
    audited = False

    class InputSerializer(serializers.Serializer):
        """Unsaved text of flows and of the manifest, by path."""

        overrides = serializers.DictField(child=serializers.CharField(trim_whitespace=False), default=dict)

    class OutputSerializer(serializers.Serializer):
        diagnostics = inline_serializer(
            many=True,
            fields={
                "severity": serializers.ChoiceField(choices=["error", "warning"]),
                "message": serializers.CharField(),
                "file": serializers.CharField(allow_blank=True),
                "node": serializers.CharField(allow_null=True),
                "field": serializers.CharField(allow_blank=True),
                "line": serializers.IntegerField(),
                "code": serializers.CharField(),
            },
        )
        schemas = serializers.DictField(
            child=serializers.DictField(child=serializers.CharField()),
            help_text="Dataset, then column to type",
        )
        ops = serializers.DictField(
            child=serializers.ListField(child=serializers.DictField(child=serializers.CharField())),
            help_text="Schemas before the first op and after each op of a query transform",
        )
        steps = serializers.DictField(
            child=inline_serializer(
                fields={
                    "type": serializers.CharField(),
                    "outputs": serializers.ListField(child=serializers.CharField()),
                    "action": serializers.ChoiceField(choices=["build", "reuse", "inline", "keep"]),
                    "reason": serializers.CharField(),
                    "fingerprint": serializers.CharField(),
                    "settled": serializers.BooleanField(),
                }
            ),
            help_text="By transform, or by dataset for one that is read",
        )

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        overrides, found = serializer.validated_data["overrides"], project_get(slug=project)
        # A check asks the connections of the project, so what nobody has saved yet takes the scope for saving it.
        editor = scope_granted(
            user=request.user, scope=Scope.FLOW_WRITE, project=project, environment="", token=request.auth
        )
        if overrides and not editor:
            self.permission_denied(request, message=f"Missing scope {Scope.FLOW_WRITE}")
        # It runs the code of python transforms as well, which has a scope of its own.
        granted = scope_granted(
            user=request.user, scope=Scope.CODE_WRITE, project=project, environment="", token=request.auth
        )
        if not granted and code_is_new(project=found, refs=[branch_of(self.env)], files=overrides):
            self.permission_denied(request, message=f"Missing scope {Scope.CODE_WRITE}")
        result = check_run(project=found, environment=self.env, overrides=overrides)
        data = self.OutputSerializer(result).data
        return Response(data)
