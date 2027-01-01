from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.scopes import scope_granted
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.models import MAIN
from datenstrecke.projects.selectors.files import code_is_new
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.projects.services.branches import branch_create, branch_delete, branch_update, source_ref
from datenstrecke.runs.selectors.branches import branch_state_list


class BranchListApi(BaseApi):
    """Every branch with its last commit, its distance to `main`, and what its environment stores."""

    scope = Scope.FLOW_READ

    class OutputSerializer(serializers.Serializer):
        branches = inline_serializer(
            many=True,
            fields={
                "name": serializers.CharField(),
                "environment": serializers.CharField(),
                "protected": serializers.BooleanField(),
                "commit": inline_serializer(
                    fields={
                        "id": serializers.CharField(),
                        "message": serializers.CharField(),
                        "author": serializers.CharField(),
                        "email": serializers.CharField(),
                        "created_at": serializers.DateTimeField(),
                        "parents": serializers.ListField(child=serializers.CharField()),
                    }
                ),
                "ahead": serializers.IntegerField(),
                "behind": serializers.IntegerField(),
                "storage": serializers.IntegerField(),
                "last_built_at": serializers.DateTimeField(allow_null=True),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        branches = branch_state_list(project=project_get(slug=project))
        data = self.OutputSerializer({"branches": branches}).data
        return Response(data)


class BranchCreateApi(BaseApi):
    """Create a branch. Its environment starts with the snapshots of the one it comes from, and copies no data."""

    scope = Scope.FLOW_WRITE

    class InputSerializer(serializers.Serializer):
        name = serializers.CharField(max_length=100)
        start = serializers.CharField(max_length=100, default=MAIN)

    class OutputSerializer(serializers.Serializer):
        name = serializers.CharField()
        commit = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values = serializer.validated_data
        commit = branch_create(project=project_get(slug=project), **values)
        data = self.OutputSerializer({"name": values["name"], "commit": commit}).data
        return Response(data)


class BranchDeleteApi(BaseApi):
    """Delete a branch and its environment, and close its open merge request. `main` cannot be deleted."""

    scope = Scope.FLOW_WRITE

    class InputSerializer(serializers.Serializer):
        name = serializers.CharField()

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        branch_delete(project=project_get(slug=project), **serializer.validated_data)
        data = self.OutputSerializer({"deleted": True}).data
        return Response(data)


class BranchUpdateApi(BaseApi):
    """Merge `main` into a branch, or what the git host has, with the text of the files that had conflicts."""

    scope = Scope.FLOW_WRITE

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        resolutions = serializers.DictField(child=serializers.CharField(trim_whitespace=False), default=dict)
        source = serializers.ChoiceField(
            choices=["main", "remote", "remote-main"],
            default="main",
            help_text="`remote` is the same branch on the git host, and `remote-main` is `main` there",
        )

    class OutputSerializer(serializers.Serializer):
        commit = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values, found = serializer.validated_data, project_get(slug=project)
        # What stands on one of the two sides is no new code.
        refs = [values["branch"], source_ref(branch=values["branch"], source=values["source"])]
        granted = scope_granted(
            user=request.user, scope=Scope.CODE_WRITE, project=project, environment="", token=request.auth
        )
        if not granted and code_is_new(project=found, refs=refs, files=values["resolutions"]):
            self.permission_denied(request, message=f"Missing scope {Scope.CODE_WRITE}")
        commit = branch_update(project=found, actor=request.user, **values)
        data = self.OutputSerializer({"commit": commit}).data
        return Response(data)
