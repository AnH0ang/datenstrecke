from functools import cache
from tempfile import TemporaryDirectory
from typing import Any, ClassVar, Literal

import polars as pl
from pydantic import Field

from datenstrecke.connections.types.fetched import BaseFetchedConnection
from datenstrecke.connections.types.fields import Multiline
from datenstrecke.connections.types.file_format import Format, Options, Storage
from datenstrecke.connections.types.ssh import SshServer
from datenstrecke.core.exceptions import DefinitionError


class Sftp(BaseFetchedConnection):
    """Files on a server that is reached over SSH."""

    secrets: ClassVar[tuple[str, ...]] = ("password", "private_key", "private_key_passphrase")
    tuning: ClassVar[tuple[str, ...]] = ("root", "user")
    type: Literal["sftp"] = "sftp"
    host: str = Field(description="Such as sftp.example.com")
    port: int = 22
    host_key: str = Field(
        default="",
        description="The key of the server, or its fingerprint with SHA256 in front. A test shows it",
    )
    root: str = Field(default="", description="The folder, such as /exports. Empty is the one of the user")
    user: str
    password: str = ""
    private_key: Multiline = Field(default="", description="In the place of a password: a key in PEM format")
    private_key_passphrase: str = Field(default="", description="Only for a private key that is encrypted")

    def base(self) -> str:
        return self.root or "."

    def identity(self) -> str:
        return f"sftp://{self.host}:{self.port}/{self.root.lstrip('/')}"

    def filesystem(self) -> tuple[Any, str]:
        return connected(self), self.base()

    def put(self, frame: pl.LazyFrame, path: str, found: Format, options: Options) -> None:
        """Under another name first, because whoever waits for the file must not find half of it."""
        files, part = self.filesystem()[0], f"{path}.part"
        with TemporaryDirectory(prefix="datenstrecke-") as folder:
            copy = f"{folder}/rows"
            found.sink(frame, copy, options, Storage())
            files.put_file(copy, part)
        try:
            files.mv(part, path)
        except OSError:
            # Not every server can put a file in the place of another one.
            if files.exists(path):
                files.rm_file(path)
            files.ftp.rename(part, path)

    def server(self) -> SshServer:
        return SshServer(
            self.host,
            self.port,
            self.user,
            self.host_key,
            self.password,
            self.private_key,
            self.private_key_passphrase,
        )


@cache
def connected(connection: Sftp) -> Any:
    """One sign-in for everything that a task does there."""
    try:
        from fsspec.implementations.sftp import SFTPFileSystem
        from paramiko import AuthenticationException, SSHException
    except ModuleNotFoundError as error:
        message = "An sftp connection needs paramiko. Add it to the dependencies of the project"
        raise DefinitionError(message, field="connection") from error
    server = connection.server()
    try:
        return SFTPFileSystem(connection.host, host_key_policy=server.policy(), **server.options())
    except AuthenticationException:
        raise DefinitionError(f"{connection.host} refuses the sign-in", field="connection") from None
    except SSHException as error:
        raise ConnectionError(f"{connection.host}: {error}") from None
