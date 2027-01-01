from rest_framework import serializers
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.common.utils import get_object
from datenstrecke.notebooks.models import NotebookSession
from datenstrecke.notebooks.selectors import notebook_session_open
from datenstrecke.notebooks.services.sessions import notebook_session_start, notebook_session_stop
from datenstrecke.projects.selectors.projects import project_get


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


class NotebookSessionOpenApi(BaseApi):
    """The address that opens a running session of the caller in the browser. It can hold a ticket that works for a
    minute, so it is asked for right before it is used."""

    scope = Scope.NOTEBOOK_RUN

    class OutputSerializer(serializers.Serializer):
        url = serializers.CharField()

    def get(self, request: Request, project: str, session: str) -> Response:
        found = get_object(NotebookSession, id=session, project__slug=project, environment=self.env, owner=request.user)
        data = self.OutputSerializer({"url": notebook_session_open(session=found)}).data
        return Response(data)
