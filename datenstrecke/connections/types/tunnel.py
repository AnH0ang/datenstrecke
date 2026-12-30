"""A way to a database that only an SSH server can reach."""

import logging
import select
import socket
from contextlib import suppress
from threading import Thread
from typing import Any

from datenstrecke.connections.types.ssh import SshServer
from datenstrecke.core.exceptions import DefinitionError

PIECE = 65_536


class Tunnel:
    """A port of this machine that leads to a place behind an SSH server, until it is closed."""

    def __init__(self, server: SshServer, host: str, port: int) -> None:
        self.server, self.host, self.far_port = server, host, port
        self.client = self.sign_in()
        self.transport = self.client.get_transport()
        self.transport.set_keepalive(30)
        try:
            # A driver could only say that somebody has hung up. This says whether the server gets there.
            self.channel().close()
            self.listener = socket.create_server(("127.0.0.1", 0))
        except BaseException:
            self.client.close()
            raise
        self.port: int = self.listener.getsockname()[1]
        Thread(target=self.accept, daemon=True).start()

    def sign_in(self) -> Any:
        try:
            from paramiko import AuthenticationException, SSHClient, SSHException
        except ModuleNotFoundError as error:
            message = "An SSH server in front of a database needs paramiko. Add it to the dependencies of the project"
            raise DefinitionError(message, field="connection") from error
        client = SSHClient()
        client.set_missing_host_key_policy(self.server.policy())
        try:
            client.connect(self.server.host, **self.server.options())
        except AuthenticationException:
            client.close()
            raise DefinitionError(
                f"The SSH server {self.server.host} refuses the sign-in", field="connection"
            ) from None
        except (SSHException, OSError) as error:
            client.close()
            raise ConnectionError(f"The SSH server {self.server.host}: {error}") from None
        except BaseException:
            client.close()
            raise
        return client

    @property
    def alive(self) -> bool:
        return self.transport.is_active()

    def channel(self) -> Any:
        from paramiko import SSHException

        try:
            return self.transport.open_channel("direct-tcpip", (self.host, self.far_port), ("127.0.0.1", 0), timeout=10)
        except (SSHException, OSError, EOFError) as error:
            place = f"{self.host}:{self.far_port}"
            raise ConnectionError(
                f"The SSH server {self.server.host} does not get to {place}: {error or 'It hung up'}"
            ) from None

    def accept(self) -> None:
        while True:
            try:
                near, _ = self.listener.accept()
            except OSError:
                return
            Thread(target=self.carry, args=(near,), daemon=True).start()

    def carry(self, near: socket.socket) -> None:
        """Pass on what both sides say, until one of them hangs up."""
        with near:
            try:
                far = self.channel()
            except ConnectionError as error:
                logging.getLogger("datenstrecke").warning(str(error))
                return
            other = {near: far, far: near}
            # The way can end while somebody still speaks, or while it is being closed.
            with suppress(OSError, EOFError), far:
                while True:
                    for end in select.select([near, far], [], [])[0]:
                        piece = end.recv(PIECE)
                        if not piece:
                            return
                        other[end].sendall(piece)

    def close(self) -> None:
        with suppress(OSError):
            # On Linux, closing a socket does not wake up who waits at it.
            self.listener.shutdown(socket.SHUT_RDWR)
        self.listener.close()
        self.client.close()
