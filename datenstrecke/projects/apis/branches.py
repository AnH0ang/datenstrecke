from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN, environment_of
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.projects.services.branches import branch_create, branch_delete, branch_update
from datenstrecke.runs.selectors.nodes import executions_latest
from datenstrecke.runs.selectors.snapshots import storage_used


class BranchListApi(BaseApi):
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
        found = project_get(slug=project)
        rows = []
        for branch in repositories.branch_list(project):
            environment = environment_of(branch.name)
            built = [item.finished_at for item in executions_latest(project=found, environment=environment).values()]
            rows.append(
                {
                    "name": branch.name,
                    "environment": environment,
                    "protected": branch.name == MAIN,
                    "commit": branch.commit,
                    "ahead": branch.ahead,
                    "behind": branch.behind,
                    "storage": storage_used(project=found, environment=environment),
                    "last_built_at": max((time for time in built if time), default=None),
                }
            )
        data = self.OutputSerializer({"branches": rows}).data
        return Response(data)


class BranchCreateApi(BaseApi):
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
    """Merge `main` into a branch, with the text of the files that had conflicts."""

    scope = Scope.FLOW_WRITE

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        resolutions = serializers.DictField(child=serializers.CharField(trim_whitespace=False), default=dict)

    class OutputSerializer(serializers.Serializer):
        commit = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        commit = branch_update(project=project_get(slug=project), actor=request.user, **serializer.validated_data)
        data = self.OutputSerializer({"commit": commit}).data
        return Response(data)
