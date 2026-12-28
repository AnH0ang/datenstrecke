from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors import scope_granted
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.projects.models import PROD
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.runs.services.publishing import branch_publish


class BranchPublishApi(BaseApi):
    """Merge a branch into `main`, after its flow tests and its check with the connections of `prod` pass.

    If the project asks for it, somebody who has no commit on the branch has to approve it first.
    """

    scope = Scope.FLOW_PUBLISH

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        build = serializers.BooleanField(default=False, help_text="Build prod afterwards")
        unreviewed = serializers.BooleanField(
            default=False, help_text="Without the approval that the project asks for. Takes the scope `instance:admin`"
        )

    class OutputSerializer(serializers.Serializer):
        commit = serializers.CharField()
        run = serializers.UUIDField(allow_null=True)

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        self.audit_target = f"{values['branch']} without a review" if values["unreviewed"] else values["branch"]
        needed = [
            *([Scope.FLOW_RUN, Scope.CONNECTION_USE] if values["build"] else []),
            *([Scope.INSTANCE_ADMIN] if values["unreviewed"] else []),
        ]
        for scope in needed:
            if not scope_granted(user=request.user, scope=scope, project=project, environment=PROD, token=request.auth):
                self.permission_denied(request, message=f"Missing scope {scope}")
        commit, run = branch_publish(project=project_get(slug=project), actor=request.user, **values)
        data = self.OutputSerializer({"commit": commit, "run": run.id if run else None}).data
        return Response(data)
