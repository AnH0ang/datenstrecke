"""What the databases have in common that have a host and a port: an SSH server can stand in front of them."""

from abc import ABC
from threading import Lock
from typing import ClassVar, Self

from pydantic import Field, model_validator

from datenstrecke.connections.types.databases import BaseDatabaseConnection
from datenstrecke.connections.types.fields import Multiline
from datenstrecke.connections.types.ssh import SshServer
from datenstrecke.connections.types.tunnel import Tunnel

OPEN: dict["BaseTunneledConnection", Tunnel] = {}
LOCK = Lock()


class BaseTunneledConnection(BaseDatabaseConnection, ABC):
    ssh_secrets: ClassVar[tuple[str, ...]] = ("ssh_password", "ssh_private_key", "ssh_private_key_passphrase")
    ssh_host: str = Field(default="", description="Only for a database behind an SSH server: the address of that one")
    ssh_port: int = 22
    ssh_user: str = ""
    ssh_host_key: str = Field(
        default="",
        description="The key of the SSH server, or its fingerprint with SHA256 in front. A test shows it",
    )
    ssh_password: str = ""
    ssh_private_key: Multiline = Field(default="", description="In the place of a password: a key in PEM format")
    ssh_private_key_passphrase: str = Field(default="", description="Only for a private key that is encrypted")

    @model_validator(mode="after")
    def ssh_complete(self) -> Self:
        if self.ssh_host and not self.ssh_user:
            raise ValueError("The SSH server needs ssh_user")
        return self

    def behind(self, place: str) -> str:
        """Where it points. The same address means another machine behind another server."""
        return f"{place} behind {self.ssh_host}:{self.ssh_port}" if self.ssh_host else place

    def way(self, host: str, port: int) -> tuple[str, int]:
        """Where a driver has to connect to: the database itself, or the end of a tunnel on this machine."""
        if not self.ssh_host:
            return host, port
        with LOCK:
            tunnel = OPEN.get(self)
            if tunnel is None or not tunnel.alive:
                if tunnel:
                    tunnel.close()
                server = SshServer(
                    self.ssh_host,
                    self.ssh_port,
                    self.ssh_user,
                    self.ssh_host_key,
                    self.ssh_password,
                    self.ssh_private_key,
                    self.ssh_private_key_passphrase,
                )
                tunnel = OPEN[self] = Tunnel(server, host, port)
            return "127.0.0.1", tunnel.port

    def close(self) -> None:
        with LOCK:
            tunnel = OPEN.pop(self, None)
        if tunnel:
            tunnel.close()
