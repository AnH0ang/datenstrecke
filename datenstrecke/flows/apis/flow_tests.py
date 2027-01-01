from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.scopes import scope_granted
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.flows.services.checks import flow_tests_run
from datenstrecke.projects.models import branch_of
from datenstrecke.projects.selectors.files import code_is_new
from datenstrecke.projects.selectors.projects import project_get


class TestRunApi(BaseApi):
    """Run the flow tests of a branch against their fixtures."""

    __test__ = False
    scope = Scope.FLOW_RUN

    class FilterSerializer(serializers.Serializer):
        ref = serializers.CharField(
            default="", allow_blank=True, help_text="Branch or commit. That of env when omitted"
        )

    class InputSerializer(serializers.Serializer):
        """Unsaved text of flows, of the manifest and of files in `tests/`, by path."""

        overrides = serializers.DictField(child=serializers.CharField(trim_whitespace=False), default=dict)

    class OutputSerializer(serializers.Serializer):
        tests = inline_serializer(
            many=True,
            fields={
                "__test__": False,
                "file": serializers.CharField(),
                "name": serializers.CharField(),
                "transform": serializers.CharField(allow_blank=True),
                "passed": serializers.BooleanField(),
                "message": serializers.CharField(allow_blank=True),
            },
        )

    def post(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        ref, overrides = filters_serializer.validated_data["ref"], serializer.validated_data["overrides"]
        found = project_get(slug=project)
        # A test runs the code of its transform, so trying code out takes the same scope as saving it.
        granted = scope_granted(
            user=request.user, scope=Scope.CODE_WRITE, project=project, environment="", token=request.auth
        )
        if not granted and code_is_new(project=found, refs=[ref or branch_of(self.env)], files=overrides):
            self.permission_denied(request, message=f"Missing scope {Scope.CODE_WRITE}")
        result = flow_tests_run(project=found, environment=self.env, ref=ref, overrides=overrides)
        data = self.OutputSerializer(result).data
        return Response(data)
