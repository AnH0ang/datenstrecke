from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import ENV, BaseApi
from datenstrecke.notebooks.models import NotebookSession
from datenstrecke.notebooks.selectors import notebook_list, notebook_session_at, notebook_session_list
from datenstrecke.notebooks.services import notebook_create, notebook_session_start, notebook_session_stop
from datenstrecke.projects.models import PROD, branch_of
from datenstrecke.projects.selectors import project_get


class NotebookListApi(BaseApi):
    scope = Scope.FLOW_READ
    parameters = [ENV]

    class OutputSerializer(serializers.Serializer):
        class SessionSerializer(serializers.Serializer):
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

        class NotebookSerializer(serializers.Serializer):
            path = serializers.CharField()
            size = serializers.IntegerField()

        notebooks = NotebookSerializer(many=True)
        sessions = SessionSerializer(many=True)

    def get(self, request: Request, project: str) -> Response:
        found, environment = project_get(slug=project), request.query_params.get("env", PROD)
        return self.answer(
            {
                "notebooks": notebook_list(project=found, ref=branch_of(environment)),
                "sessions": notebook_session_list(project=found, environment=environment),
            }
        )


class NotebookCreateApi(BaseApi):
    scope = Scope.CODE_WRITE

    class InputSerializer(serializers.Serializer):
        branch = serializers.CharField()
        name = serializers.RegexField(r"^[a-z][a-z0-9_]*$", max_length=64)
        dataset = serializers.RegexField(r"^[a-z0-9_.]*$", allow_blank=True, default="")

    class OutputSerializer(serializers.Serializer):
        path = serializers.CharField()

    def post(self, request: Request, project: str) -> Response:
        path = notebook_create(project=project_get(slug=project), actor=self.user, **self.read(request))
        return self.answer({"path": path})


class NotebookSessionStartApi(BaseApi):
    scope = Scope.NOTEBOOK_RUN

    class InputSerializer(serializers.Serializer):
        path = serializers.CharField()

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
        session = notebook_session_start(
            project=project_get(slug=project), environment=self.env, actor=self.user, **self.read(request)
        )
        return self.answer(session)


class NotebookSessionGetApi(BaseApi):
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
        return self.answer(
            get_object_or_404(NotebookSession, id=session, project__slug=project, environment=self.env, owner=self.user)
        )


class NotebookSessionStopApi(BaseApi):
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
        found = get_object_or_404(
            NotebookSession, id=session, project__slug=project, environment=self.env, owner=self.user
        )
        return self.answer(notebook_session_stop(session=found))


class GateNotebookApi(BaseApi):
    """Caddy asks before each request to a session. The answer names the worker that hosts it."""

    class OutputSerializer(serializers.Serializer):
        allowed = serializers.BooleanField()

    def get(self, request: Request) -> Response:
        session = notebook_session_at(uri=request.headers.get("X-Forwarded-Uri", ""), user=self.user)
        if session is None:
            self.permission_denied(request, message="Only the owner of a running session can open it")
        assert session
        return Response({"allowed": True}, headers={"X-Upstream": session.address})
