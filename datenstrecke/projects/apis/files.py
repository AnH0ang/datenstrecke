from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.models import MAIN
from datenstrecke.projects.selectors.files import agents_file_get, file_get, file_list, flow_file_list
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.projects.services.commits import file_merge


class FileListApi(BaseApi):
    """The path, hash and size of every file of a branch or commit, without the text."""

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

        listing = file_list(project=project_get(slug=project), **filters_serializer.validated_data)
        data = self.OutputSerializer(listing).data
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

        listing = flow_file_list(project=project_get(slug=project), **filters_serializer.validated_data)
        data = self.OutputSerializer(listing).data
        return Response(data)


class FileGetApi(BaseApi):
    """The text of one file of a branch or commit, with the hash that a commit of an edit has to carry."""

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

        file = file_get(project=project_get(slug=project), path=path, **filters_serializer.validated_data)
        data = self.OutputSerializer(file).data
        return Response(data)


class AgentsFileGetApi(BaseApi):
    """The rules of a project for language models: `AGENTS.md` in its root, as the assistant and other agents get it."""

    scope = Scope.FLOW_READ

    class FilterSerializer(serializers.Serializer):
        ref = serializers.CharField(default=MAIN, help_text="Branch or commit")

    class OutputSerializer(serializers.Serializer):
        text = serializers.CharField(allow_blank=True, help_text="Empty if there is no such file")
        size = serializers.IntegerField(help_text="Characters of the whole file")
        cut = serializers.BooleanField(help_text="Whether the file is longer than what a model gets")

    def get(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        found = agents_file_get(project=project_get(slug=project), **filters_serializer.validated_data)
        data = self.OutputSerializer(found).data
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
