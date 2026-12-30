"""A small SSH server for tests, on a free port of this machine. It has files, and leads on to other ports."""

import os
import select
import socket
from collections.abc import Generator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path
from threading import Thread

import paramiko
from paramiko import (
    AUTH_FAILED,
    AUTH_SUCCESSFUL,
    OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED,
    OPEN_SUCCEEDED,
    SFTP_FAILURE,
    SFTP_OK,
    SFTPAttributes,
    SFTPHandle,
    SFTPServer,
    SFTPServerInterface,
)


@dataclass
class Server(paramiko.ServerInterface):
    root: Path
    port: int
    password: str = "hush"
    client_key: paramiko.PKey | None = None
    key: paramiko.PKey = field(default_factory=lambda: paramiko.ECDSAKey.generate())
    replaces: bool = True
    """Whether it can put a file in the place of another one."""
    sessions: int = 0
    leads: bool = True
    """Whether it opens a way to another place."""
    asked: list[tuple[str, int]] = field(default_factory=list)
    """The places that somebody wanted to get to through it."""
    transports: list[paramiko.Transport] = field(default_factory=list)
    places: dict[int, tuple[str, int]] = field(default_factory=dict)

    @property
    def active(self) -> int:
        """How many are signed in."""
        return sum(transport.is_active() for transport in self.transports)

    def get_allowed_auths(self, username: str) -> str:
        return "password,publickey"

    def check_auth_password(self, username: str, password: str) -> int:
        return AUTH_SUCCESSFUL if (username, password) == ("etl", self.password) else AUTH_FAILED

    def check_auth_publickey(self, username: str, key: paramiko.PKey) -> int:
        return AUTH_SUCCESSFUL if key == self.client_key else AUTH_FAILED

    def check_channel_request(self, kind: str, chanid: int) -> int:
        return OPEN_SUCCEEDED

    def check_channel_direct_tcpip_request(
        self, chanid: int, origin: tuple[str, int], destination: tuple[str, int]
    ) -> int:
        self.asked.append(destination)
        self.places[chanid] = destination
        return OPEN_SUCCEEDED if self.leads else OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED


class Handle(SFTPHandle):
    def stat(self) -> SFTPAttributes:
        return SFTPAttributes.from_stat(os.fstat(self.readfile.fileno()))  # type: ignore[attr-defined]


class Files(SFTPServerInterface):
    def __init__(self, server: Server) -> None:
        super().__init__(server)
        self.server = server

    def place(self, path: str) -> Path:
        """The folder of the user is the root of the server."""
        return self.server.root / self.canonicalize(path).lstrip("/")

    def list_folder(self, path: str) -> list[SFTPAttributes] | int:
        try:
            return [SFTPAttributes.from_stat(item.stat(), item.name) for item in self.place(path).iterdir()]
        except OSError as error:
            return SFTPServer.convert_errno(error.errno or 0)

    def stat(self, path: str) -> SFTPAttributes | int:
        try:
            return SFTPAttributes.from_stat(self.place(path).stat())
        except OSError as error:
            return SFTPServer.convert_errno(error.errno or 0)

    lstat = stat

    def open(self, path: str, flags: int, attr: SFTPAttributes) -> SFTPHandle | int:
        try:
            file = os.fdopen(
                os.open(self.place(path), flags, 0o644), "rb" if flags & (os.O_WRONLY | os.O_RDWR) == 0 else "wb"
            )
        except OSError as error:
            return SFTPServer.convert_errno(error.errno or 0)
        handle = Handle(flags)
        handle.readfile = handle.writefile = file  # type: ignore[attr-defined]
        return handle

    def mkdir(self, path: str, attr: SFTPAttributes) -> int:
        self.place(path).mkdir()
        return SFTP_OK

    def remove(self, path: str) -> int:
        self.place(path).unlink()
        return SFTP_OK

    def rename(self, oldpath: str, newpath: str) -> int:
        if self.place(newpath).exists():
            return SFTP_FAILURE
        self.place(oldpath).rename(self.place(newpath))
        return SFTP_OK

    def posix_rename(self, oldpath: str, newpath: str) -> int:
        if not self.server.replaces:
            return SFTP_FAILURE
        self.place(oldpath).replace(self.place(newpath))
        return SFTP_OK


def lead(server: Server, transport: paramiko.Transport) -> None:
    """Carry what comes through each way that somebody opens to the place, and back."""
    kept = []
    while transport.is_active():
        channel = transport.accept(1)
        if channel is None:
            continue
        # A session of SFTP ends when nobody holds it.
        kept.append(channel)
        if channel.chanid in server.places:
            Thread(target=carry, args=(channel, server.places.pop(channel.chanid)), daemon=True).start()


def carry(channel: paramiko.Channel, place: tuple[str, int]) -> None:
    with suppress(OSError, EOFError), channel, socket.create_connection(place) as far:
        other = {channel: far, far: channel}
        while True:
            for end in select.select([channel, far], [], [])[0]:
                piece = end.recv(65_536)
                if not piece:
                    return
                other[end].sendall(piece)


@contextmanager
def serving(root: Path) -> Generator[Server]:
    listener = socket.create_server(("127.0.0.1", 0))
    server = Server(root, listener.getsockname()[1])

    def accept() -> None:
        while True:
            try:
                client, _ = listener.accept()
            except OSError:
                return
            transport = paramiko.Transport(client)
            server.transports.append(transport)
            transport.add_server_key(server.key)
            transport.set_subsystem_handler("sftp", SFTPServer, Files)
            try:
                transport.start_server(server=server)
                server.sessions += 1
                Thread(target=lead, args=(server, transport), daemon=True).start()
            except (paramiko.SSHException, EOFError, OSError):
                # Somebody who hangs up at once resets the connection. The next one still wants an answer.
                continue

    Thread(target=accept, daemon=True).start()
    try:
        yield server
    finally:
        listener.close()
        for transport in server.transports:
            transport.close()
