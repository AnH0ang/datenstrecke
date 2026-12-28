from rest_framework import serializers
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.projects.selectors.uploads import upload_list
from datenstrecke.projects.services.uploads import upload_create, upload_delete


class UploadListApi(BaseApi):
    """The files of the built-in `project` connection."""

    scope = Scope.CONNECTION_READ

    class OutputSerializer(serializers.Serializer):
        files = inline_serializer(
            many=True,
            fields={
                "name": serializers.CharField(),
                "size": serializers.IntegerField(),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        data = self.OutputSerializer({"files": upload_list(project=project_get(slug=project))}).data
        return Response(data)


class UploadCreateApi(BaseApi):
    """Upload a file to the built-in `project` connection. It replaces a file with the same name."""

    scope = Scope.FLOW_WRITE
    parser_classes = [MultiPartParser]

    class InputSerializer(serializers.Serializer):
        file = serializers.FileField()

    class OutputSerializer(serializers.Serializer):
        name = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        name = upload_create(project=project_get(slug=project), **serializer.validated_data)
        data = self.OutputSerializer({"name": name}).data
        return Response(data)


class UploadDeleteApi(BaseApi):
    """Delete a file of the built-in `project` connection, also when a dataset still reads it."""

    scope = Scope.CONNECTION_WRITE

    class InputSerializer(serializers.Serializer):
        name = serializers.CharField()

    class OutputSerializer(serializers.Serializer):
        deleted = serializers.BooleanField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        upload_delete(project=project_get(slug=project), **serializer.validated_data)
        data = self.OutputSerializer({"deleted": True}).data
        return Response(data)
