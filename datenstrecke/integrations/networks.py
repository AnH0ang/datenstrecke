"""Which addresses projects may reach. Whoever writes a project chooses where it connects to, so the services of the
installation and the metadata of the cloud are closed to them."""

import socket
from functools import cache
from ipaddress import IPv4Address, IPv4Network, IPv6Address, IPv6Network, ip_address, ip_network
from pathlib import Path
from urllib.parse import urlsplit

import psutil
from django.conf import settings

type Address = IPv4Address | IPv6Address
type Network = IPv4Network | IPv6Network

ALWAYS_CLOSED = [
    ip_network(text) for text in ("0.0.0.0/8", "127.0.0.0/8", "169.254.0.0/16", "::/128", "::1/128", "fe80::/10")
]
"""This machine, and whatever answers on its own link, such as the metadata of a cloud."""

PRIVATE = [ip_network(text) for text in ("10.0.0.0/8", "100.64.0.0/10", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7")]


METADATA = ip_network("169.254.0.0/16")
"""Where a cloud tells a machine who it is, and gives it the key to its buckets."""


def networks_reachable() -> list[Network]:
    return [ip_network(text, strict=False) for text in settings.REACHABLE_NETWORKS]


def metadata_needed() -> bool:
    """Whether steps open a bucket with the identity of the machine, as they did before there was a jail.

    That identity opens the snapshots of every project. So it ends where the operator insists on the jail.
    """
    return settings.SANDBOX == "auto" and "://" in settings.DATENSTRECKE_STORE


@cache
def networks_own() -> list[Network]:
    """In a container of Docker, the networks it is in, because the database and the other services are there as well.

    Anywhere else, that would be the network of the company.
    """
    found: list[Network] = []
    if not Path("/.dockerenv").exists():
        return found
    for addresses in psutil.net_if_addrs().values():
        for item in addresses:
            if item.family == socket.AF_INET and item.netmask and not ip_address(item.address).is_loopback:
                found.append(ip_network(f"{item.address}/{item.netmask}", strict=False))
    return found


def services_own() -> list[Network]:
    """The addresses of the database, Temporal and MLflow, which can be in another network."""
    places = {
        settings.DATABASES["default"].get("HOST") or "",
        settings.TEMPORAL_ADDRESS.rpartition(":")[0],
        urlsplit(settings.MLFLOW_TRACKING_URI).hostname or "",
    }
    return [ip_network(address) for host in places if host for address in addresses_of(host)]


def addresses_of(host: str) -> list[Address]:
    """What a name stands for now. A name that leads nowhere has no addresses."""
    try:
        found = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except OSError:
        return []
    return [*dict.fromkeys(ip_address(str(item[4][0]).partition("%")[0]) for item in found)]


def networks_closed() -> list[Network]:
    """What projects can't reach, as far as `networks_reachable` says nothing else."""
    private = [] if settings.ALLOW_PRIVATE_NETWORKS else PRIVATE
    return [*dict.fromkeys([*ALWAYS_CLOSED, *private, *networks_own(), *services_own()])]


def address_allowed(address: Address) -> bool:
    """Whether the server may connect to an address that somebody has typed."""
    if isinstance(address, IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    if any(address in network for network in networks_reachable()):
        return True
    if address.is_multicast or address.is_reserved:
        return False
    return not any(address in network for network in networks_closed())
