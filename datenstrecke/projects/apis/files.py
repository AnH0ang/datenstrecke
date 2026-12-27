from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.engine.flow import MANIFEST, flow_files
from datenstrecke.projects import repositories
from datenstrecke.projects.models import MAIN
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.projects.services.commits import file_merge


class FileListApi(BaseApi):
    scope = Scope.FLOW_READ

    class FilterSerializer(serializers.Serializer):
        ref = serializers.CharField(default=MAIN, help_text="Branch or commit")

    class OutputSerializer(serializers.Serializer):
        commit = serializers.CharField()
        files = inline_serializer(
            many=True,
            fields={
                "path": serializers.CharField(),
                "hash": serializers.CharField(),
                "size": serializers.IntegerField(),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        ref = filters_serializer.validated_data["ref"]
        commit = repositories.commit_get(project, ref).id
        data = self.OutputSerializer({"commit": commit, "files": repositories.file_list(project, commit)}).data
        return Response(data)


class FlowFileListApi(BaseApi):
    """The text of every flow and of the manifest at once: what the editor opens."""

    scope = Scope.FLOW_READ

    class FilterSerializer(serializers.Serializer):
        ref = serializers.CharField(default=MAIN, help_text="Branch or commit")

    class OutputSerializer(serializers.Serializer):
        commit = serializers.CharField()
        files = inline_serializer(
            many=True,
            fields={
                "path": serializers.CharField(),
                "hash": serializers.CharField(),
                "content": serializers.CharField(),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        commit = repositories.commit_get(project, filters_serializer.validated_data["ref"]).id
        hashes = {file.path: file.hash for file in repositories.file_list(project, commit)}
        texts = repositories.files_read(project, commit)
        files = [
            {"path": path, "hash": hashes[path], "content": texts[path]}
            for path in [MANIFEST, *flow_files(texts)]
            if path in texts
        ]
        data = self.OutputSerializer({"commit": commit, "files": files}).data
        return Response(data)


class FileGetApi(BaseApi):
    scope = Scope.FLOW_READ

    class FilterSerializer(serializers.Serializer):
        ref = serializers.CharField(default=MAIN, help_text="Branch or commit")

    class OutputSerializer(serializers.Serializer):
        path = serializers.CharField()
        hash = serializers.CharField()
        content = serializers.CharField()

    def get(self, request: Request, project: str, path: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        content, digest = repositories.file_read(project, filters_serializer.validated_data["ref"], path)
        data = self.OutputSerializer({"path": path, "hash": digest, "content": content}).data
        return Response(data)


class FileMergeApi(BaseApi):
    """Merge an edit that was based on an older version with the version on the branch."""

    scope = Scope.FLOW_READ

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        path = serializers.CharField()
        base_hash = serializers.CharField(allow_null=True)
        content = serializers.CharField(trim_whitespace=False)

    class OutputSerializer(serializers.Serializer):
        content = serializers.CharField()
        conflict = serializers.BooleanField()
        base_hash = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        merged = file_merge(project=project_get(slug=project), **serializer.validated_data)
        data = self.OutputSerializer(merged).data
        return Response(data)
