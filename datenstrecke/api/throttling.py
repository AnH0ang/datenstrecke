"""Limits for what nobody has to sign in for. Each process of the API counts for itself."""

import hashlib
import re
from ipaddress import IPv6Address, IPv6Network, ip_address
from typing import Any

from rest_framework.throttling import SimpleRateThrottle

from datenstrecke.common.utils import email_normalize


def client_name(address: str) -> str:
    """Whom a limit counts, by the address in the network. With IPv6, everybody has at least 2**64 addresses, so all of
    them count as one. Some proxies write the port behind an address, which is another one for each connection."""
    if address.startswith("["):
        address = address[1:].partition("]")[0]
    elif address.count(":") == 1:
        address = address.partition(":")[0]
    try:
        found = ip_address(address)
    except ValueError:
        return address
    if isinstance(found, IPv6Address):
        return str(found.ipv4_mapped or IPv6Network((found, 64), strict=False))
    return str(found)


class BaseClientThrottle(SimpleRateThrottle):
    """A limit for each client. How far away the client is, `DATENSTRECKE_PROXY_HOPS` says."""

    def get_ident(self, request: Any) -> str:
        return client_name(super().get_ident(request) or "")


class ClientThrottle(BaseClientThrottle):
    """Attempts to sign in, to sign up and to use a link."""

    rate = "100/hour"

    def get_cache_key(self, request: Any, view: Any) -> str:
        return f"client:{self.get_ident(request)}"


class RecoveryThrottle(BaseClientThrottle):
    """Recovery codes. They also work while the codes of the app are blocked, so this limit is for the client that
    tries, and never for the account."""

    rate = "20/hour"

    def get_cache_key(self, request: Any, view: Any) -> str | None:
        code = str(request.data.get("code", "")) if isinstance(request.data, dict) else ""
        return None if re.fullmatch(r"\s*\d{3}\s*\d{3}\s*", code) else f"recovery:{self.get_ident(request)}"


class AddressThrottle(SimpleRateThrottle):
    """Mails to one e-mail address, whoever asks for them, and also when nobody has that address."""

    rate = "5/hour"

    def get_cache_key(self, request: Any, view: Any) -> str:
        email = str(request.data.get("email", "")) if isinstance(request.data, dict) else ""
        return f"address:{hashlib.sha256(email_normalize(email).encode()).hexdigest()}"
