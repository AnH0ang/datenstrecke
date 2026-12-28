"""Finds out who asks: from the cookie of the Studio, or from the token of the CLI."""

from litestar.connection import ASGIConnection
from litestar.datastructures import Cookie
from litestar.middleware import AbstractAuthenticationMiddleware, AuthenticationResult
from litestar.middleware.csrf import CSRFMiddleware
from litestar.types import Receive, Scope, Send

from datenstrecke.server import config
from datenstrecke.server.domain.accounts.services.sessions import LASTS, BrowserSessionService
from datenstrecke.server.domain.accounts.services.tokens import TokenService
from datenstrecke.server.lib.exceptions import AuthenticationError
from datenstrecke.server.settings import settings_get

COOKIE = "sessionid"


def session_cookie(key: str) -> Cookie:
    """Without a key, the browser forgets the cookie."""
    return Cookie(
        key=COOKIE,
        value=key,
        max_age=int(LASTS.total_seconds()) if key else 0,
        httponly=True,
        secure=settings_get().server.secure_cookies,
        samesite="lax",
    )


def bearer_of(connection: ASGIConnection) -> str | None:
    """The CLI and CI: `Authorization: Bearer dst_…`."""
    kind, _, secret = connection.headers.get("Authorization", "").partition(" ")
    return secret.strip() if kind.lower() == "bearer" else None


class AuthenticationMiddleware(AbstractAuthenticationMiddleware):
    """Puts a `Principal` into the request, or None. Whether that is enough is up to the guards."""

    async def authenticate_request(self, connection: ASGIConnection) -> AuthenticationResult:
        secret, key = bearer_of(connection), connection.cookies.get(COOKIE)
        if secret is None and not key:
            return AuthenticationResult(user=None, auth=None)
        session = config.alchemy.provide_session(connection.app.state, connection.scope)
        if secret is None:
            return AuthenticationResult(user=await BrowserSessionService(session).find(key or ""), auth=None)
        principal = await TokenService(session).use(secret)
        if principal is None:
            raise AuthenticationError(
                "The token is unknown, expired or revoked", headers={"WWW-Authenticate": "Bearer"}
            )
        return AuthenticationResult(user=principal, auth=principal.token)


class SessionCsrfMiddleware(CSRFMiddleware):
    """Another site can only abuse a cookie, so a request without one needs no token against that.

    The page of the Studio sets the cookie with the token, and no answer of the API does.
    """

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        connection: ASGIConnection = ASGIConnection(scope)
        if (
            scope.get("method") in self.config.safe_methods
            or COOKIE not in connection.cookies
            or bearer_of(connection) is not None
        ):
            await self.app(scope, receive, send)
        else:
            await super().__call__(scope, receive, send)
