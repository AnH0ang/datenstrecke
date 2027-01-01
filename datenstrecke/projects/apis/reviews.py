from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.projects.services.reviews import branch_approve, review_ask, review_refuse, review_withdraw


class BranchApproveApi(BaseApi):
    """Approve a branch, so that it can be published. It takes a person who has no commit on it."""

    scope = Scope.FLOW_PUBLISH

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        commit = serializers.CharField(help_text="The last commit of the branch, which was looked at")
        comment = serializers.CharField(allow_blank=True, default="", max_length=2000)

    class OutputSerializer(serializers.Serializer):
        reviewer = serializers.CharField(source="reviewer.label")
        commit = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        self.audit_target = f"{values['branch']} at {values['commit'][:7]}"
        approval = branch_approve(project=project_get(slug=project), actor=request.user, **values)
        data = self.OutputSerializer(approval).data
        return Response(data)


class ReviewAskApi(BaseApi):
    """Ask people to look at a branch. They find it in their inbox, and get a mail if the installation can send one."""

    scope = Scope.FLOW_WRITE

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        reviewers = serializers.ListField(
            child=serializers.UUIDField(), min_length=1, max_length=10, help_text="People who may publish the project"
        )
        message = serializers.CharField(allow_blank=True, default="", max_length=2000)

    class OutputSerializer(serializers.Serializer):
        asked = serializers.IntegerField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        self.audit_target = values["branch"]
        review_ask(project=project_get(slug=project), actor=request.user, **values)
        data = self.OutputSerializer({"asked": len(values["reviewers"])}).data
        return Response(data)


class ReviewWithdrawApi(BaseApi):
    """Take back that somebody should look at a branch."""

    scope = Scope.FLOW_WRITE

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        reviewer = serializers.UUIDField()

    class OutputSerializer(serializers.Serializer):
        withdrawn = serializers.BooleanField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        self.audit_target = serializer.validated_data["branch"]
        review_withdraw(project=project_get(slug=project), **serializer.validated_data)
        data = self.OutputSerializer({"withdrawn": True}).data
        return Response(data)


class ReviewRefuseApi(BaseApi):
    """Say what has to change on a branch before it can be published. Only somebody who was asked can do that."""

    scope = Scope.FLOW_PUBLISH

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        commit = serializers.CharField(help_text="The last commit of the branch, which was looked at")
        comment = serializers.CharField(max_length=2000)

    class OutputSerializer(serializers.Serializer):
        reviewer = serializers.CharField(source="reviewer.label")
        commit = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        self.audit_target = f"{values['branch']} at {values['commit'][:7]}"
        refused = review_refuse(project=project_get(slug=project), actor=request.user, **values)
        data = self.OutputSerializer(refused).data
        return Response(data)
