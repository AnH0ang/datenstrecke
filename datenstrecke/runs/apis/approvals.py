from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.runs.selectors.runs import run_get
from datenstrecke.runs.services.approvals import approval_decide


class ApprovalDecideApi(BaseApi):
    """Approve or reject the new snapshot of a dataset, which a run waits for. A rejection fails the step."""

    scope = Scope.RUN_APPROVE

    class InputSerializer(serializers.Serializer):
        approve = serializers.BooleanField()
        comment = serializers.CharField(allow_blank=True, default="", max_length=2000)

    class OutputSerializer(serializers.Serializer):
        node = serializers.CharField()
        status = serializers.CharField()

    def post(self, request: Request, project: str, run: str, node: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        found = run_get(project=project_get(slug=project), environment=self.env, run=run)
        approval = approval_decide(run=found, node=node, actor=request.user, **serializer.validated_data)
        data = self.OutputSerializer(approval).data
        return Response(data)
