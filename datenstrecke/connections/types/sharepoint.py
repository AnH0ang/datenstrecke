from functools import cache
from typing import Any, ClassVar, Literal

from pydantic import Field, field_validator

from datenstrecke.connections.types.base import Entry
from datenstrecke.connections.types.fetched import BaseFetchedConnection
from datenstrecke.connections.types.graph import GraphFileSystem, GraphTransport
from datenstrecke.connections.types.inside import leaves
from datenstrecke.connections.types.service import JsonService
from datenstrecke.connections.types.tokens import token_source
from datenstrecke.connections.types.web import address_check
from datenstrecke.core.exceptions import DefinitionError

SERVICE = "https://graph.microsoft.com/v1.0"
SIGN_IN = "https://login.microsoftonline.com"
SCOPE = "https://graph.microsoft.com/.default"
"""Everything that an administrator has granted the app."""
TIMEOUT = 60
"""Seconds for an answer, and for each piece of a file."""


class SharePoint(BaseFetchedConnection):
    """Files in a library of SharePoint, or in OneDrive for work or school."""

    secrets: ClassVar[tuple[str, ...]] = ("client_secret",)
    tuning: ClassVar[tuple[str, ...]] = ("site", "library", "root", "client_id")
    type: Literal["sharepoint"] = "sharepoint"
    site: str = Field(description="The address of the site, such as https://contoso.sharepoint.com/sites/Finance")
    library: str = Field(default="", description="The document library. Empty is the one of every site, Documents")
    root: str = Field(default="", description="The folder, such as Reports/2026. Empty is the whole library")
    tenant: str = Field(
        pattern=r"^[\w.-]+$", description="The directory ID of your organization, or its domain, such as contoso.com"
    )
    client_id: str = Field(description="The application ID that Microsoft Entra gave to the app")
    client_secret: str = Field(default="", description="The value of a client secret of the app, and not its ID")

    @field_validator("site")
    @classmethod
    def site_in_the_cloud(cls, site: str) -> str:
        site = address_check(site)
        if not site.partition("://")[2].partition("/")[0].endswith(".sharepoint.com"):
            raise ValueError(
                "The address of a site in Microsoft 365 is under sharepoint.com. A server of your own cannot be reached"
            )
        return site

    @field_validator("root")
    @classmethod
    def root_inside(cls, root: str) -> str:
        if leaves(root):
            raise ValueError("The folder must stay inside the library")
        return root

    def base(self) -> str:
        return f"/{self.root.strip('/')}"

    def identity(self) -> str:
        return f"{self.site}/{self.library}{self.base()}".rstrip("/")

    def filesystem(self) -> tuple[Any, str]:
        return connected(self), self.base()

    def browse(self, prefix: str = "") -> list[Entry]:
        if not prefix:
            try:
                self.filesystem()[0].info(self.base())
            except FileNotFoundError:
                message = f"There is no folder {self.root} in the library"
                raise DefinitionError(message, field="connection") from None
        return super().browse(prefix)


@cache
def connected(connection: SharePoint) -> GraphFileSystem:
    """One client for everything that a task does there."""
    address = f"{SIGN_IN}/{connection.tenant}/oauth2/v2.0/token"
    tokens = token_source(address, connection.client_id, connection.client_secret.strip(), SCOPE, TIMEOUT)
    service = JsonService(SERVICE, tokens=tokens, timeout=TIMEOUT, transport=GraphTransport)
    return GraphFileSystem(service, connection.site, connection.library)
