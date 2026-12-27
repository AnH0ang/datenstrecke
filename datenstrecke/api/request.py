from rest_framework import request

from datenstrecke.authentication.models import Token
from datenstrecke.users.models import User


class Request(request.Request):
    """For type hints: who asks. Only a public operation can get an `AnonymousUser` here."""

    user: User  # pyrefly: ignore[bad-override-mutable-attribute]
    auth: Token | None  # pyrefly: ignore[bad-override-mutable-attribute]
    """The token that signed the request, or None for a session."""
