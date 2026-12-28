"""Writes every change, and every refusal, to the audit log."""

from functools import cache
from typing import Any, cast

from litestar import Request
from litestar.enums import ScopeType
from litestar.handlers import HTTPRouteHandler
from litestar.middleware import ASGIMiddleware
from litestar.types import ASGIApp, Message, Receive, Scope, Send

from datenstrecke.server import config
from datenstrecke.server.db import models as m
from datenstrecke.server.domain.access.guards import Requires
from datenstrecke.server.domain.access.principal import Principal

TARGET = "audit_target"


def audit_target(request: Request, *names: str) -> None:
    """Name what a request is about when its address does not."""
    request.scope["state"][TARGET] = ", ".join(names)


def entry_make(principal: Principal, operation: str, **values: str) -> m.AuditEntry:
    """What a request names can be anything, so it is cut to what fits. A long name must not fail the request."""
    columns: Any = m.AuditEntry.__table__.columns
    return m.AuditEntry(
        principal=principal.user.email or principal.user.username,
        token=principal.token.name if principal.token else "",
        operation=operation,
        **{name: value[: columns[name].type.length] for name, value in values.items()},
    )


@cache
def scope_of(handler: HTTPRouteHandler) -> str:
    """The scope that an operation names first. One that depends on the body is in the option `scope`."""
    guards = (guard.scopes[0] for guard in handler.resolve_guards() if isinstance(guard, Requires))
    return next(guards, handler.opt.get("scope", ""))


class AuditMiddleware(ASGIMiddleware):
    """Every POST is written down, and every GET that says `audited=True`.

    The entry is in the database before the answer leaves, so nobody has an answer that the log does not know about.
    """

    scopes = (ScopeType.HTTP,)

    async def handle(self, scope: Scope, receive: Receive, send: Send, next_app: ASGIApp) -> None:
        handler, principal = cast(HTTPRouteHandler, scope["route_handler"]), scope.get("user")
        if principal is None or not handler.opt.get("audited", scope.get("method") == "POST"):
            await next_app(scope, receive, send)
            return

        async def send_audited(message: Message) -> None:
            if message["type"] == "http.response.start":
                await self.write(scope, handler, principal, message["status"])
            await send(message)

        await next_app(scope, receive, send_audited)

    async def write(self, scope: Scope, handler: HTTPRouteHandler, principal: Principal, status: int) -> None:
        request: Request = Request(scope)
        address = [str(value) for name, value in request.path_params.items() if name != "project"]
        named = scope["state"].get(TARGET)
        entry = entry_make(
            principal,
            handler.handler_name,
            scope=scope_of(handler),
            project=request.path_params.get("project", ""),
            environment=request.query_params.get("env", ""),
            target="/".join([*address, *([named] if named else [])]),
            outcome="allowed" if status < 400 else "denied" if status in (401, 403) else "failed",
            request_id=request.headers.get("X-Request-Id", ""),
        )
        async with config.alchemy.open(direct=True) as session:
            session.add(entry)
            await session.flush()
