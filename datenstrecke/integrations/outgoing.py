"""Calls of the server to addresses that people type in: language models, webhooks and git hosts.

A name can lead somewhere else the second time that somebody asks for it. So it is not enough to look where it leads and
to call it then. These calls go through a small proxy inside of this process. It looks a name up once, refuses addresses
that are closed to projects, and connects to the very address that it has looked at. It also sees every redirect.
"""

import re
import socket
import threading
from functools import cache
from urllib.parse import urlsplit
from urllib.request import getproxies

import structlog
from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.core.relay import pipe
from datenstrecke.integrations.networks import address_allowed, addresses_of

logger = structlog.get_logger(__name__)

HEAD = 64 * 1024
"""How long the first lines of a request may be."""


class ClosedError(OSError):
    """The address is closed to projects."""


def address_check(url: str) -> None:
    """Say right away that an address is closed. A name that leads nowhere is an error of whoever calls it."""
    host = urlsplit(url).hostname or ""
    if any(not address_allowed(address) for address in addresses_of(host)):
        raise ApplicationError(
            _("{host} is in a network that is closed to projects"), code="address_closed", values={"host": host}
        )


def proxy_get() -> str | None:
    """The proxy for such a call. Where the operator has one, that one decides what is open."""
    return None if getproxies() else proxy_start()


@cache
def proxy_start() -> str:
    """One for each process, for as long as it lives. Only this machine reaches it."""
    listener = socket.create_server(("127.0.0.1", 0))

    def serve() -> None:
        while True:
            near, _ = listener.accept()
            threading.Thread(target=request_serve, args=(near,), daemon=True).start()

    threading.Thread(target=serve, daemon=True, name="outgoing").start()
    return f"http://127.0.0.1:{listener.getsockname()[1]}"


def connect(host: str, port: int) -> socket.socket:
    """A connection to an address that was checked, and not to a name."""
    problem: OSError = OSError(f"{host} is unknown")
    for address in addresses_of(host):
        if not address_allowed(address):
            raise ClosedError(f"{host} is in a network that is closed to projects")
        try:
            return socket.create_connection((str(address), port), 10)
        except OSError as error:
            problem = error
    raise problem


def head_read(near: socket.socket) -> tuple[bytes, bytes]:
    """The first lines of a request, and what came with them."""
    held = b""
    while b"\r\n\r\n" not in held:
        part = near.recv(4096)
        if not part or len(held) > HEAD:
            raise OSError("The request has no end")
        held += part
    head, _, rest = held.partition(b"\r\n\r\n")
    return head, rest


def request_serve(near: socket.socket) -> None:
    with near:
        try:
            near.settimeout(30)
            head, rest = head_read(near)
            line, _, headers = head.partition(b"\r\n")
            method, target, version = line.decode("latin-1").split(" ")
            tunnel = method == "CONNECT"
            parts = urlsplit(f"//{target}" if tunnel else target)
            if not parts.hostname:
                raise OSError("The request names no host")
            try:
                far = connect(parts.hostname, parts.port or (443 if tunnel else 80))
            except OSError as error:
                closed = isinstance(error, ClosedError)
                logger.warning("a call of the server was refused", host=parts.hostname, closed=closed, error=str(error))
                status = "403 Closed to projects" if closed else "502 Cannot be reached"
                near.sendall(f"HTTP/1.1 {status}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode())
                return
            with far:
                far.settimeout(None)
                near.settimeout(None)
                if tunnel:
                    near.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
                else:
                    # One request for each connection, so that the next one is checked as well.
                    kept = re.sub(rb"(?im)^(proxy-[^:\r\n]*|connection):[^\r\n]*(\r\n|$)", b"", headers).strip(b"\r\n")
                    path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
                    far.sendall(f"{method} {path} {version}\r\n".encode() + kept + b"\r\nConnection: close\r\n\r\n")
                far.sendall(rest)
                back = threading.Thread(target=pipe, args=(near, far), daemon=True)
                back.start()
                pipe(far, near)
        except (OSError, ValueError):
            return
