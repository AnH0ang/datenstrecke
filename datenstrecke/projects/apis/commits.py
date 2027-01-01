from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.access.selectors.scopes import scope_granted
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.models import MAIN
from datenstrecke.projects.selectors.commits import commit_has_code, commit_list
from datenstrecke.projects.selectors.files import code_is_new, path_is_code
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.projects.services.commits import FileWrite, commit_create, commit_revert


class CommitListApi(BaseApi):
    """The last 50 commits up to a branch or commit, newest first."""

    scope = Scope.FLOW_READ

    class FilterSerializer(serializers.Serializer):
        ref = serializers.CharField(default=MAIN, help_text="Branch or commit")

    class OutputSerializer(serializers.Serializer):
        commits = inline_serializer(
            many=True,
            fields={
                "id": serializers.CharField(),
                "message": serializers.CharField(),
                "author": serializers.CharField(),
                "email": serializers.CharField(),
                "created_at": serializers.DateTimeField(),
                "parents": serializers.ListField(child=serializers.CharField()),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        commits = commit_list(project=project_get(slug=project), **filters_serializer.validated_data)
        data = self.OutputSerializer({"commits": commits}).data
        return Response(data)


class CommitCreateApi(BaseApi):
    """Validate one or more files and commit them. Each file carries the hash it was based on."""

    scope = Scope.FLOW_WRITE

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        message = serializers.CharField(max_length=2000, allow_blank=True, default="")
        files = inline_serializer(
            many=True,
            allow_empty=False,
            fields={
                "path": serializers.CharField(max_length=300),
                "content": serializers.CharField(allow_blank=True, allow_null=True, trim_whitespace=False),
                "base_hash": serializers.CharField(allow_null=True, default=None),
            },
        )

    class OutputSerializer(serializers.Serializer):
        commit = serializers.CharField()
        changed = serializers.BooleanField()
        files = inline_serializer(
            many=True,
            fields={
                "path": serializers.CharField(),
                "hash": serializers.CharField(allow_null=True),
                "content": serializers.CharField(allow_null=True),
            },
        )

    def scopes_needed(self, request: Request) -> list[Scope]:
        files = request.data.get("files", []) if isinstance(request.data, dict) else []
        paths = [str(file.get("path", "")) for file in files if isinstance(file, dict)]
        code = [path for path in paths if path_is_code(path)]
        needed = [Scope.FLOW_WRITE] if len(code) < len(paths) or not paths else []
        return [*needed, *([Scope.CODE_WRITE] if code else [])]

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values, found = serializer.validated_data, project_get(slug=project)
        files = [FileWrite(**file) for file in values.pop("files")]
        # The paths have said whether there is a file of code. A flow can hold code as well.
        texts, refs = {file.path: file.content for file in files}, [values["branch"]]
        granted = scope_granted(
            user=request.user, scope=Scope.CODE_WRITE, project=project, environment="", token=request.auth
        )
        if not granted and code_is_new(project=found, refs=refs, files=texts):
            self.permission_denied(request, message=f"Missing scope {Scope.CODE_WRITE}")
        commit = commit_create(project=found, files=files, actor=request.user, **values)
        data = self.OutputSerializer(commit).data
        return Response(data)


class CommitRevertApi(BaseApi):
    """Undo a commit with a new one on a branch other than `main`. To undo code takes the scope `code:write` as well."""

    scope = Scope.FLOW_WRITE

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        commit = serializers.CharField()

    class OutputSerializer(serializers.Serializer):
        commit = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        values, found = serializer.validated_data, project_get(slug=project)
        granted = scope_granted(
            user=request.user, scope=Scope.CODE_WRITE, project=project, environment="", token=request.auth
        )
        if not granted and commit_has_code(project=found, commit=values["commit"]):
            self.permission_denied(request, message=f"Missing scope {Scope.CODE_WRITE}")
        commit = commit_revert(project=found, actor=request.user, **values)
        data = self.OutputSerializer({"commit": commit}).data
        return Response(data)
