import atexit
import shutil
from functools import cache
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from typing import Any, ClassVar, Literal

import polars as pl
from pydantic import Field

from datenstrecke.engine.connections.fields import Multiline
from datenstrecke.engine.connections.files import BaseFileConnection
from datenstrecke.engine.connections.formats import Format, Options, Storage, format_of
from datenstrecke.engine.connections.local import Local
from datenstrecke.engine.connections.place import Place
from datenstrecke.engine.errors import DefinitionError


class Sftp(BaseFileConnection):
    """Files on a server that is reached over SSH."""

    secrets: ClassVar[tuple[str, ...]] = ("password", "private_key", "private_key_passphrase")
    type: Literal["sftp"] = "sftp"
    host: str = Field(description="Such as sftp.example.com")
    port: int = 22
    host_key: str = Field(
        default="", description="The key of the server or its fingerprint, as SHA256:…. A test shows which one it has"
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

    def scan(self, place: Place) -> pl.LazyFrame:
        return self.fetched(place, None)

    def head(self, place: Place, rows: int) -> pl.LazyFrame:
        return self.fetched(place, rows).head(rows)

    def fetched(self, place: Place, rows: int | None) -> pl.LazyFrame:
        """Polars has no way to such a server, so the files are copied to this machine. A few rows need not all."""
        self.single(place)
        names = [name for name, _ in self.listing(place.path or "")]
        if not names:
            raise DefinitionError(f"No file at {place.path}", field="path", code="missing_source")
        folder, files, count = Path(mkdtemp(prefix="datenstrecke-")), self.filesystem()[0], 0
        atexit.register(shutil.rmtree, folder, ignore_errors=True)
        copies = Local(root=str(folder))
        for name in names:
            path = self.relative(name)
            (folder / path).parent.mkdir(parents=True, exist_ok=True)
            files.get_file(name, str(folder / path))
            if rows is not None:
                one = place.model_copy(update={"path": path, "file_column": None})
                count += copies.scan(one).select(pl.len()).collect().item()
                if count >= rows:
                    break
        return copies.scan(place)

    def sink(self, frame: pl.LazyFrame, place: Place) -> None:
        self.single(place)
        super().sink(frame, place)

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

    def single(self, place: Place) -> None:
        if not place.path:
            raise DefinitionError("An sftp connection takes a path", field="path")
        if (found := format_of(place.path, place.format)).folder:
            message = f"{found.name} is a folder of files that change together. An sftp connection takes single files"
            raise DefinitionError(message, field="format")

    def key(self) -> Any:
        """The private key, whatever kind it is of."""
        from paramiko import ECDSAKey, Ed25519Key, PasswordRequiredException, RSAKey, SSHException

        for kind in (Ed25519Key, ECDSAKey, RSAKey):
            try:
                return kind.from_private_key(StringIO(self.private_key), self.private_key_passphrase or None)
            except PasswordRequiredException:
                raise DefinitionError("The private key needs its passphrase", field="connection") from None
            except (SSHException, ValueError):
                continue
        raise DefinitionError("The private key or its passphrase is wrong", field="connection")

    def policy(self) -> Any:
        """Accepts the server only when it shows the key that the connection states."""
        from paramiko import MissingHostKeyPolicy

        host, stated = self.host, self.host_key.split()

        class Stated(MissingHostKeyPolicy):
            def missing_host_key(self, client: Any, hostname: str, key: Any) -> None:
                if key.fingerprint in stated or key.get_base64() in stated:
                    return
                advice = (
                    "This is not the one in the connection. Ask who runs the server before you change it"
                    if stated
                    else "Compare it with what the one who runs the server says, and enter it as the host key"
                )
                raise DefinitionError(
                    f"{host} shows the host key {key.fingerprint} ({key.get_name()}). {advice}", field="connection"
                )

        return Stated()


@cache
def connected(connection: Sftp) -> Any:
    """One sign-in for everything that a task does there."""
    try:
        from fsspec.implementations.sftp import SFTPFileSystem
        from paramiko import AuthenticationException, SSHException
    except ModuleNotFoundError as error:
        message = "An sftp connection needs paramiko. Add it to the dependencies of the project"
        raise DefinitionError(message, field="connection") from error
    own = bool(connection.password or connection.private_key)
    try:
        return SFTPFileSystem(
            connection.host,
            port=connection.port,
            username=connection.user,
            password=connection.password or None,
            pkey=connection.key() if connection.private_key else None,
            host_key_policy=connection.policy(),
            # Without credentials, the ones of the machine are tried.
            allow_agent=not own,
            look_for_keys=not own,
            timeout=10,
            banner_timeout=10,
            auth_timeout=20,
        )
    except AuthenticationException:
        raise DefinitionError(f"{connection.host} refuses the sign-in", field="connection") from None
    except SSHException as error:
        raise ConnectionError(f"{connection.host}: {error}") from None
