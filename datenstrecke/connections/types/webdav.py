from base64 import b64encode
from functools import cache
from tempfile import TemporaryDirectory
from typing import Any, ClassVar, Literal

import polars as pl
from pydantic import Field, field_validator

from datenstrecke.connections.types.base import Entry
from datenstrecke.connections.types.dav import DavFileSystem
from datenstrecke.connections.types.fetched import BaseFetchedConnection
from datenstrecke.connections.types.formats import Format, Options, Storage
from datenstrecke.connections.types.inside import leaves
from datenstrecke.connections.types.web import address_check
from datenstrecke.core.exceptions import DefinitionError


class WebDav(BaseFetchedConnection):
    """Files in Nextcloud, ownCloud, or on another server that speaks WebDAV."""

    secrets: ClassVar[tuple[str, ...]] = ("password",)
    tuning: ClassVar[tuple[str, ...]] = ("root", "user", "timeout")
    type: Literal["webdav"] = "webdav"
    url: str = Field(
        description="The WebDAV address, such as https://cloud.example.com/remote.php/dav/files/etl. "
        "Nextcloud shows it in the settings of its files"
    )
    root: str = Field(default="", description="The folder, such as exports. Empty is everything at the address")
    user: str = ""
    password: str = Field(default="", description="In Nextcloud an app password, which can be taken back alone")
    timeout: int = Field(default=60, ge=1, description="Seconds to wait for the next piece of an answer")

    @field_validator("url")
    @classmethod
    def url_plain(cls, url: str) -> str:
        return address_check(url)

    @field_validator("root")
    @classmethod
    def root_inside(cls, root: str) -> str:
        if leaves(root):
            raise ValueError("The folder must stay inside the address")
        return root

    def base(self) -> str:
        return f"/{self.root.strip('/')}"

    def identity(self) -> str:
        return f"{self.url}{self.base()}".rstrip("/")

    def filesystem(self) -> tuple[Any, str]:
        return connected(self), self.base()

    def put(self, frame: pl.LazyFrame, path: str, found: Format, options: Options) -> None:
        """Straight to its name. The server puts it there when it is complete, and links to the file go on working."""
        with TemporaryDirectory(prefix="datenstrecke-") as folder:
            found.sink(frame, f"{folder}/rows", options, Storage())
            self.filesystem()[0].put_file(f"{folder}/rows", path)

    def browse(self, prefix: str = "") -> list[Entry]:
        if not prefix:
            try:
                self.filesystem()[0].info(self.base())
            except FileNotFoundError:
                message = f"There is no folder at {self.identity()}. Check the address and the user in it"
                raise DefinitionError(message, field="connection") from None
        return super().browse(prefix)


@cache
def connected(connection: WebDav) -> DavFileSystem:
    """One client for everything that a task does there."""
    pair = b64encode(f"{connection.user}:{connection.password}".encode()).decode()
    return DavFileSystem(connection.url, f"Basic {pair}", connection.timeout)
