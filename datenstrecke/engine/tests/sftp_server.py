"""A small SFTP server for tests, on a free port of this machine."""

import os
import socket
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from threading import Thread

import paramiko
from paramiko import (
    AUTH_FAILED,
    AUTH_SUCCESSFUL,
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

    def get_allowed_auths(self, username: str) -> str:
        return "password,publickey"

    def check_auth_password(self, username: str, password: str) -> int:
        return AUTH_SUCCESSFUL if (username, password) == ("etl", self.password) else AUTH_FAILED

    def check_auth_publickey(self, username: str, key: paramiko.PKey) -> int:
        return AUTH_SUCCESSFUL if key == self.client_key else AUTH_FAILED

    def check_channel_request(self, kind: str, chanid: int) -> int:
        return OPEN_SUCCEEDED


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


@contextmanager
def serving(root: Path) -> Generator[Server]:
    listener = socket.create_server(("127.0.0.1", 0))
    server, transports = Server(root, listener.getsockname()[1]), []

    def accept() -> None:
        while True:
            try:
                client, _ = listener.accept()
            except OSError:
                return
            transport = paramiko.Transport(client)
            transports.append(transport)
            transport.add_server_key(server.key)
            transport.set_subsystem_handler("sftp", SFTPServer, Files)
            try:
                transport.start_server(server=server)
                server.sessions += 1
            except (paramiko.SSHException, EOFError):
                continue

    Thread(target=accept, daemon=True).start()
    try:
        yield server
    finally:
        listener.close()
        for transport in transports:
            transport.close()
