from collections.abc import Iterable

from litestar.enums import ScopeType
from litestar.middleware import ASGIMiddleware
from litestar.types import ASGIApp, Receive, Scope, Send

from datenstrecke.server.lib.exceptions import ApplicationError


class HostMiddleware(ASGIMiddleware):
    """Answers only to the names of the installation, on any port.

    The address of a link can come from the request, and nobody should be able to point one somewhere else. The check of
    Litestar compares the port as well, so it refuses an installation that is not on the usual one.
    """

    scopes = (ScopeType.HTTP,)

    def __init__(self, names: Iterable[str]) -> None:
        self.names = {name.lower() for name in names}

    async def handle(self, scope: Scope, receive: Receive, send: Send, next_app: ASGIApp) -> None:
        given = next((value for name, value in scope["headers"] if name == b"host"), b"").decode("latin-1")
        if given.partition(":")[0].lower() not in self.names:
            raise ApplicationError("This host name does not belong to the installation", code="unknown_host")
        await next_app(scope, receive, send)
