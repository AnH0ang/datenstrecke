from typing import override

from rest_framework import authentication, exceptions
from rest_framework.request import Request

from datenstrecke.authentication.models import Token
from datenstrecke.authentication.services import token_use
from datenstrecke.users.models import User


class SessionAuthentication(authentication.SessionAuthentication):
    """The Studio: a session cookie, and the CSRF token on every POST."""

    @override
    def authenticate_header(self, request: Request) -> str:
        # Makes a missing sign-in a 401, so that the Studio can tell it from a missing scope.
        return "Session"


class TokenAuthentication(authentication.BaseAuthentication):
    """The CLI and CI: `Authorization: Bearer dst_…`."""

    @override
    def authenticate(self, request: Request) -> tuple[User, Token] | None:
        kind, _, secret = request.headers.get("Authorization", "").partition(" ")
        if kind.lower() != "bearer":
            return None
        token = token_use(secret=secret.strip())
        if token is None:
            raise exceptions.AuthenticationFailed("The token is unknown, expired or revoked")
        return token.user, token

    @override
    def authenticate_header(self, request: Request) -> str:
        return "Bearer"
