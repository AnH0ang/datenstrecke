"""How often a client may try to sign in and up. The counts are in the database, as the API has several processes."""

import hashlib

from rest_framework.request import Request
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView


def client_of(request: Request) -> str:
    """The proxy names the client and drops what the client says about itself."""
    return request.META.get("HTTP_X_CLIENT_IP") or request.META.get("REMOTE_ADDR", "")


class ClientThrottle(SimpleRateThrottle):
    """All attempts to sign in from one address, whatever the account."""

    scope = "client"
    rate = "300/hour"

    def subject(self, request: Request) -> str:
        return client_of(request)

    def get_cache_key(self, request: Request, view: APIView) -> str:
        return f"throttle:{self.scope}:{hashlib.sha256(self.subject(request).encode()).hexdigest()}"


class SignInThrottle(ClientThrottle):
    """Wrong passwords for one account from one address. A right one clears the count."""

    scope = "sign_in"
    rate = "20/hour"

    def subject(self, request: Request) -> str:
        email = request.data.get("email") if isinstance(request.data, dict) else ""
        return f"{client_of(request)} {str(email).strip().lower()}"

    def forget(self, request: Request, view: APIView) -> None:
        self.cache.delete(self.get_cache_key(request, view))


class SignUpThrottle(ClientThrottle):
    """Sign-ups from one address, refused ones too, so that nobody can test many addresses either."""

    scope = "sign_up"
    rate = "20/hour"
