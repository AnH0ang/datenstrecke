from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

from django.conf import settings
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from datenstrecke.access.scopes import Scope
from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.api.utils import inline_serializer
from datenstrecke.common.utils import get_object
from datenstrecke.notebooks.models import NotebookSession
from datenstrecke.notebooks.selectors import (
    COOKIE,
    TICKET,
    notebook_host_known,
    notebook_list,
    notebook_session_at,
    notebook_session_list,
    notebook_session_open,
    pass_check,
    pass_make,
)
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


class GateNotebookApi(BaseApi):
    """Caddy asks before each request to a session. The answer names the worker that hosts it.

    At the address of the Studio, the caller is signed in. The domain of the notebooks knows nobody: a request shows the
    ticket from the Studio there, gets a cookie for this one session, and is sent on without the ticket.
    """

    public = True

    class OutputSerializer(serializers.Serializer):
        allowed = serializers.BooleanField()

    def get(self, request: Request) -> Response:
        uri = request.headers.get("X-Forwarded-Uri", "")
        session, parts = notebook_session_at(uri=uri), urlsplit(uri)
        if session and settings.NOTEBOOK_HOST:
            query = parse_qs(parts.query, keep_blank_values=True)
            ticket = query.pop(TICKET, [""])[0]
            here = request.headers.get("X-Forwarded-Host", "") == session.host
            if here and ticket and pass_check(session=session, kind=TICKET, text=ticket):
                return self.cookie_give(session, urlunsplit(parts._replace(query=urlencode(query, doseq=True))))
            held = request.COOKIES.get(COOKIE, "")
            allowed = here and pass_check(session=session, kind=COOKIE, text=held)
        else:
            allowed = session is not None and session.owner == request.user
        if session is None or not allowed or not session.owner.is_active:
            raise PermissionDenied("Only the owner of a running session can open it")
        data = self.OutputSerializer({"allowed": True}).data
        # Only the Studio may show it in a frame.
        return Response(data, headers={"X-Upstream": session.address, "X-Studio": settings.STUDIO_URL or "'self'"})

    def cookie_give(self, session: NotebookSession, uri: str) -> Response:
        answer = Response(status=302, headers={"Location": uri})
        value = pass_make(session=session, kind=COOKIE)
        answer.set_cookie(COOKIE, value, path=session.url, secure=True, httponly=True, samesite="None")
        # In the frame of the Studio, the domain is a third party. Such a cookie counts inside of that frame only.
        answer.cookies[COOKIE]["partitioned"] = True
        return answer


class GateNotebookDomainApi(BaseApi):
    """Caddy asks before it gets a certificate for a name below the domain of the notebooks."""

    public = True

    class FilterSerializer(serializers.Serializer):
        domain = serializers.CharField(max_length=253)

    class OutputSerializer(serializers.Serializer):
        allowed = serializers.BooleanField()

    def get(self, request: Request) -> Response:
        filters_serializer = self.FilterSerializer(data=request.query_params)
        filters_serializer.is_valid(raise_exception=True)

        if not notebook_host_known(host=filters_serializer.validated_data["domain"]):
            raise PermissionDenied("Nobody has a notebook there")
        data = self.OutputSerializer({"allowed": True}).data
        return Response(data)
