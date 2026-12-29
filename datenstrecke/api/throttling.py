"""Limits for what nobody has to sign in for. Each process of the API counts for itself."""

from ipaddress import IPv6Address, IPv6Network, ip_address
from typing import Any

from rest_framework.throttling import SimpleRateThrottle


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
    """Attempts to sign in and up."""

    rate = "100/hour"

    def get_cache_key(self, request: Any, view: Any) -> str:
        return f"client:{self.get_ident(request)}"
