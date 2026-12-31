from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.common.utils import get_object
from datenstrecke.notebooks.models import NotebookSession
from datenstrecke.notebooks.selectors import notebook_list, notebook_session_at, notebook_session_list
from datenstrecke.notebooks.services import notebook_create, notebook_session_start, notebook_session_stop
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


class NotebookSessionStartApi(BaseApi):
    """Open a notebook in an editor on a worker. If the caller has an open session for it, that one is returned."""

    scope = Scope.NOTEBOOK_RUN

    class InputSerializer(serializers.Serializer):
        path = serializers.CharField()
        theme = serializers.ChoiceField(
            choices=NotebookSession.Theme.choices,
            default=NotebookSession.Theme.SYSTEM,
            help_text="How the editor looks, unless the project sets a theme. `system` follows the browser",
        )

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        path = serializers.CharField()
        environment = serializers.CharField()
        status = serializers.ChoiceField(choices=NotebookSession.Status.choices)
        owner = serializers.CharField(source="owner.label")
        owner_id = serializers.UUIDField()
        error = serializers.CharField(allow_blank=True)
        commit = serializers.CharField(allow_blank=True)
        created_at = serializers.DateTimeField()
        ended_at = serializers.DateTimeField(allow_null=True)
        url = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        session = notebook_session_start(
            project=project_get(slug=project), environment=self.env, actor=request.user, **serializer.validated_data
        )
        data = self.OutputSerializer(session).data
        return Response(data)


class NotebookSessionGetApi(BaseApi):
    """The state of a session of the caller, which says when the editor is ready."""

    scope = Scope.NOTEBOOK_RUN

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        path = serializers.CharField()
        environment = serializers.CharField()
        status = serializers.ChoiceField(choices=NotebookSession.Status.choices)
        owner = serializers.CharField(source="owner.label")
        owner_id = serializers.UUIDField()
        error = serializers.CharField(allow_blank=True)
        commit = serializers.CharField(allow_blank=True)
        created_at = serializers.DateTimeField()
        ended_at = serializers.DateTimeField(allow_null=True)
        url = serializers.CharField()

    def get(self, request: Request, project: str, session: str) -> Response:
        found = get_object(NotebookSession, id=session, project__slug=project, environment=self.env, owner=request.user)
        data = self.OutputSerializer(found).data
        return Response(data)


class NotebookSessionStopApi(BaseApi):
    """Stop a session of the caller.

    The worker then commits the notebooks that were changed in it, unless the branch is `main` or the caller may not
    write code.
    """

    scope = Scope.NOTEBOOK_RUN

    class OutputSerializer(serializers.Serializer):
        id = serializers.UUIDField()
        path = serializers.CharField()
        environment = serializers.CharField()
        status = serializers.ChoiceField(choices=NotebookSession.Status.choices)
        owner = serializers.CharField(source="owner.label")
        owner_id = serializers.UUIDField()
        error = serializers.CharField(allow_blank=True)
        commit = serializers.CharField(allow_blank=True)
        created_at = serializers.DateTimeField()
        ended_at = serializers.DateTimeField(allow_null=True)
        url = serializers.CharField()

    def post(self, request: Request, project: str, session: str) -> Response:
        found = get_object(NotebookSession, id=session, project__slug=project, environment=self.env, owner=request.user)
        stopped = notebook_session_stop(session=found)
        data = self.OutputSerializer(stopped).data
        return Response(data)


class GateNotebookApi(BaseApi):
    """Caddy asks before each request to a session. The answer names the worker that hosts it."""

    class OutputSerializer(serializers.Serializer):
        allowed = serializers.BooleanField()

    def get(self, request: Request) -> Response:
        session = notebook_session_at(uri=request.headers.get("X-Forwarded-Uri", ""), user=request.user)
        if session is None:
            self.permission_denied(request, message="Only the owner of a running session can open it")
        assert session
        data = self.OutputSerializer({"allowed": True}).data
        return Response(data, headers={"X-Upstream": session.address})
