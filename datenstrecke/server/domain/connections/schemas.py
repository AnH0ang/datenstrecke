from datetime import datetime
from typing import Annotated, Any, Literal

from msgspec import UNSET, Meta, UnsetType, field

from datenstrecke.server.db.models.connection import BindingKind, ChannelKind
from datenstrecke.server.lib.schema import Input, Output


class BindingView(Output, kw_only=True):
    """What a connection means in `prod`, or in every dev environment. Of a secret, only the name is shown."""

    kind: BindingKind
    type: str
    config: dict[str, Any]
    secret_names: list[str] = field(name="secrets")
    tested_at: datetime | None
    test_error: str


class Connection(Output):
    name: str
    description: str
    bindings: list[BindingView]
    used_by: Annotated[list[str], Meta(description="Datasets on main")]


class ConnectionList(Output):
    connections: list[Connection]


class ConnectionInput(Input):
    """A binding that is null is deleted, and one that is left out stays as it is."""

    description: Annotated[str, Meta(max_length=200)] = ""
    prod: dict[str, Any] | UnsetType | None = UNSET
    dev: dict[str, Any] | UnsetType | None = UNSET

    @property
    def bindings(self) -> dict[str, dict[str, Any] | None]:
        given = {"prod": self.prod, "dev": self.dev}
        return {kind: values for kind, values in given.items() if values is not UNSET}


class ConnectionTestInput(Input):
    kind: BindingKind


class ConnectionTest(Output):
    ok: bool
    error: str
    entries: int


class Entry(Output):
    name: str
    path: str
    kind: Literal["directory", "file", "table"]
    size: int | None


class EntryList(Output):
    entries: list[Entry]


class Channel(Output):
    """Where notifications go, and how the last message ended."""

    name: str
    kind: ChannelKind
    target: str
    sent_at: datetime | None
    send_error: str


class ChannelList(Output):
    channels: list[Channel]


class ChannelInput(Input):
    kind: ChannelKind
    target: Annotated[str, Meta(max_length=500, description="An e-mail address")] = ""
    url: Annotated[str, Meta(max_length=2000, description="Of a webhook. Kept when it is left out")] = ""
