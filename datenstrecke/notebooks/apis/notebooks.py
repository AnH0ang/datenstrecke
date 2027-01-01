from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.notebooks.models import NotebookSession
from datenstrecke.notebooks.selectors import notebook_list, notebook_session_list
from datenstrecke.notebooks.services.notebooks import notebook_create
from datenstrecke.projects.models import branch_of
from datenstrecke.projects.selectors.projects import project_get


class NotebookListApi(BaseApi):
    """The notebooks on the branch of an environment, and everybody's open sessions in it."""

    scope = Scope.FLOW_READ

    class FilterSerializer(serializers.Serializer):
        env = serializers.CharField(help_text="Environment name")

    class OutputSerializer(serializers.Serializer):
        notebooks = inline_serializer(
            many=True,
            fields={
                "path": serializers.CharField(),
                "size": serializers.IntegerField(),
            },
        )
        sessions = inline_serializer(
            many=True,
            fields={
                "id": serializers.UUIDField(),
                "path": serializers.CharField(),
                "environment": serializers.CharField(),
                "status": serializers.ChoiceField(choices=NotebookSession.Status.choices),
                "owner": serializers.CharField(source="owner.label"),
                "owner_id": serializers.UUIDField(),
                "error": serializers.CharField(allow_blank=True),
                "commit": serializers.CharField(allow_blank=True),
                "created_at": serializers.DateTimeField(),
                "ended_at": serializers.DateTimeField(allow_null=True),
                "url": serializers.CharField(),
            },
        )

    def get(self, request: Request, project: str) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        found, environment = project_get(slug=project), filters_serializer.validated_data["env"]
        data = self.OutputSerializer(
            {
                "notebooks": notebook_list(project=found, ref=branch_of(environment)),
                "sessions": notebook_session_list(project=found, environment=environment),
            }
        ).data
        return Response(data)


class NotebookCreateApi(BaseApi):
    """Commit a new notebook to a branch, empty or with a dataset already loaded."""

    scope = Scope.CODE_WRITE

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        name = serializers.RegexField(r"^[a-z][a-z0-9_]*$", max_length=64)
        dataset = serializers.RegexField(r"^[a-z0-9_.]*$", allow_blank=True, default="")

    class OutputSerializer(serializers.Serializer):
        path = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        path = notebook_create(project=project_get(slug=project), actor=request.user, **serializer.validated_data)
        data = self.OutputSerializer({"path": path}).data
        return Response(data)
