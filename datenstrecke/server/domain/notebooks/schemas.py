from datetime import datetime
from typing import Annotated
from uuid import UUID

import msgspec
from msgspec import Meta

from datenstrecke.server.db.models.notebook_session import SessionStatus
from datenstrecke.server.lib.schema import Input, Output, Text


class Notebook(Output):
    path: str
    size: int


class NotebookSession(Output, kw_only=True):
    """One notebook that is open in an editor on a worker."""

    id: UUID
    path: str
    environment: str
    status: SessionStatus
    owner_label: str = msgspec.field(name="owner")
    owner_id: UUID
    error: str
    commit: str
    created_at: datetime
    ended_at: datetime | None
    url: str


class NotebookList(Output):
    notebooks: list[Notebook]
    sessions: list[NotebookSession]


class NotebookInput(Input):
    branch: Text
    name: Annotated[str, Meta(max_length=64, pattern=r"^[a-z][a-z0-9_]*$")]
    dataset: Annotated[str, Meta(pattern=r"^[a-z0-9_.]*$", description="Loaded in the first cell")] = ""


class NotebookCreated(Output):
    path: str


class SessionInput(Input):
    path: Text
