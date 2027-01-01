from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.projects.selectors.projects import project_get
from datenstrecke.registry.selectors.training import model_notebook_get
from datenstrecke.registry.services.notebooks import model_notebook_create


class ModelCodeGetApi(BaseApi):
    """The training code of a version, as the text of a marimo notebook."""

    scope = Scope.MODEL_READ

    class FilterSerializer(serializers.Serializer):
        fingerprint = serializers.CharField(help_text="Of the snapshot of the version")

    class OutputSerializer(serializers.Serializer):
        code = serializers.CharField()

    def get(self, request: Request, project: str, node: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        code = model_notebook_get(project=project_get(slug=project), node=node, **filters_serializer.validated_data)
        data = self.OutputSerializer({"code": code}).data
        return Response(data)


class ModelNotebookCreateApi(BaseApi):
    """Commit the training code of a version to a branch, as a notebook."""

    scope = Scope.CODE_WRITE

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        name = serializers.RegexField(r"^[a-z][a-z0-9_]*$", max_length=64)
        fingerprint = serializers.CharField()

    class OutputSerializer(serializers.Serializer):
        path = serializers.CharField()

    def post(self, request: Request, project: str, node: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        path = model_notebook_create(
            project=project_get(slug=project), node=node, actor=request.user, **serializer.validated_data
        )
        data = self.OutputSerializer({"path": path}).data
        return Response(data)
