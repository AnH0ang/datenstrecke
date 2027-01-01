from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

from django.conf import settings
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from datenstrecke.api.base import BaseApi
from datenstrecke.api.request import Request
from datenstrecke.notebooks.models import NotebookSession
from datenstrecke.notebooks.selectors import (
    COOKIE,
    TICKET,
    notebook_host_known,
    notebook_session_at,
    pass_check,
    pass_make,
)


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
