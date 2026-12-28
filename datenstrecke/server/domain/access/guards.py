"""Decides who may call an operation, before anything of it runs."""

from litestar.connection import ASGIConnection
from litestar.exceptions import NotAuthorizedException, PermissionDeniedException
from litestar.handlers import BaseRouteHandler

from datenstrecke.server.domain.access.principal import Principal
from datenstrecke.server.domain.access.scopes import Scope


async def signed_in(connection: ASGIConnection, handler: BaseRouteHandler) -> None:
    """Every operation needs somebody, unless it says `public=True`."""
    if connection.scope.get("user") is None and not handler.opt.get("public"):
        raise NotAuthorizedException("Authentication credentials were not provided.")


class Requires:
    """Every scope that an operation needs. The first one is what the audit log names."""

    def __init__(self, *scopes: Scope) -> None:
        self.scopes = scopes

    async def __call__(self, connection: ASGIConnection, handler: BaseRouteHandler) -> None:
        project = connection.path_params.get("project", "")
        environment = connection.query_params.get("env", "")
        for scope in self.scopes:
            permission_check(connection.scope["user"], scope, project, environment)


def permission_check(principal: Principal, scope: Scope, project: str, environment: str = "") -> None:
    """For a scope that only the body of a request asks for."""
    if not principal.holds(scope, project, environment):
        raise PermissionDeniedException(f"Missing scope {scope}")
