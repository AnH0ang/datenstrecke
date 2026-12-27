from rest_framework import request

from datenstrecke.authentication.models import Token
from datenstrecke.users.models import User


class Request(request.Request):
    """For type hints: who asks. Only a public operation can get an `AnonymousUser` here."""

    user: User  # type: ignore[assignment]
    auth: Token | None  # type: ignore[assignment]
    """The token that signed the request, or None for a session."""
