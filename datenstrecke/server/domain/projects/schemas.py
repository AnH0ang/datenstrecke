from datetime import datetime
from typing import Annotated, Any, Literal, get_args
from uuid import UUID

import msgspec
from litestar.datastructures import UploadFile
from msgspec import UNSET, Meta, UnsetType

from datenstrecke.engine.templates import TEMPLATES
from datenstrecke.server.lib.schema import Input, Output, Text

Role = Literal["dataset", "transform"]
"""The two classes of nodes in a flow."""
ChangeStatus = Literal["added", "changed", "removed"]
Template = Literal["empty", "churn", "bikeshare"]
assert set(get_args(Template)) == set(TEMPLATES), "A new template has to be named here as well"

RemoteUrl = Annotated[str, Meta(max_length=500)]
BranchName = Annotated[str, Meta(min_length=1, max_length=100)]
Texts = dict[str, str]


class LastRun(Output):
    id: UUID
    status: str
    created_at: datetime
    finished_at: datetime | None
    trigger: str


class Health(Output):
    """The last run of an environment, and what needs attention in it."""

    last_run: LastRun | None
    failing_checks: int
    waiting: int


class Project(Output):
    """A project, with the git host it is connected to and which old snapshots it keeps."""

    id: UUID
    slug: str
    description: str
    remote_url: str
    remote_synced_at: datetime | None
    remote_error: str
    keep_snapshots: int
    keep_days: int
    created_at: datetime


class ProjectRow(Project):
    """A project in the list of all of them, with the health of `prod`."""

    health: Health


class ProjectList(Output):
    projects: list[ProjectRow]


class ProjectInput(Input):
    slug: Annotated[str, Meta(max_length=64, pattern=r"^[a-z][a-z0-9_-]*$")]
    description: Annotated[str, Meta(max_length=500)] = ""
    template: Template = "empty"
    remote_url: RemoteUrl = ""
    remote_token: Annotated[str, Meta(max_length=1000)] = ""


class ProjectChange(Input):
    """What is left out keeps its value."""

    remote_url: RemoteUrl | UnsetType = UNSET
    remote_token: Annotated[str, Meta(min_length=1, max_length=1000)] | UnsetType = UNSET
    keep_snapshots: Annotated[int, Meta(ge=1, le=1000)] | UnsetType = UNSET
    keep_days: Annotated[int, Meta(ge=0, le=3650)] | UnsetType = UNSET

    @property
    def given(self) -> dict[str, Any]:
        values = {name: getattr(self, name) for name in self.__struct_fields__}
        return {name: value for name, value in values.items() if value is not UNSET}


class ProjectConfirm(Input):
    confirm: Annotated[str, Meta(description="The key of the project")]


class Commit(Output):
    id: str
    message: str
    author: str
    email: str
    created_at: datetime
    parents: list[str]


class CommitList(Output):
    commits: list[Commit]


class Branch(Output):
    """A branch, and what its environment holds."""

    name: str
    environment: str
    protected: bool
    commit: Commit
    ahead: int
    behind: int
    storage: Annotated[int, Meta(description="Bytes of the snapshots that were built there first")]
    last_built_at: datetime | None


class BranchList(Output):
    branches: list[Branch]


class BranchInput(Input):
    name: BranchName
    start: BranchName = "main"


class BranchCreated(Output):
    name: str
    commit: str


class BranchDelete(Input):
    name: Text


class BranchUpdate(Input):
    branch: Text
    resolutions: Annotated[Texts, Meta(description="The text of each file that had conflicts")] = {}


class CommitId(Output):
    commit: str


class FileInfo(Output):
    path: str
    hash: str
    size: int


class FileList(Output):
    """The files of one commit."""

    commit: str
    files: list[FileInfo]


class TextFile(Output):
    path: str
    hash: Annotated[str, Meta(description="A commit of an edit has to carry it")]
    content: str


class TextFileList(Output):
    commit: str
    files: list[TextFile]


class FileMergeInput(Input):
    verbatim = frozenset({"content"})

    branch: Text
    path: Text
    base_hash: str | None
    content: str


class FileMerged(Output):
    content: str
    conflict: bool
    base_hash: str


class FileWrite(msgspec.Struct):
    path: Annotated[str, Meta(min_length=1, max_length=300)]
    content: Annotated[str | None, Meta(description="null deletes the file")]
    base_hash: Annotated[str | None, Meta(description="Of the version that the edit was based on")] = None


class CommitInput(Input):
    branch: Text
    files: Annotated[list[FileWrite], Meta(min_length=1)]
    message: Annotated[str, Meta(max_length=2000)] = ""


class FileWritten(Output):
    path: str
    hash: str | None
    content: str | None


class Committed(Output):
    commit: str
    changed: bool
    files: list[FileWritten]


class CommitRevert(Input):
    branch: Text
    commit: Text


class FileChange(Output):
    path: str
    status: ChangeStatus
    before: str | None
    after: str | None


class NodeChange(Output):
    node: str
    role: Role
    flow: str
    type: Annotated[str, Meta(description="Type of a transform, or kind of a dataset")]
    status: ChangeStatus


class MergeRequest(Output):
    title: str
    description: str
    author: str
    created_at: datetime


class Change(Output):
    """What a branch brings to `main`."""

    branch: str
    base: str
    head: str
    ahead: int
    behind: int
    files: list[FileChange]
    nodes: list[NodeChange]
    conflicts: Annotated[Texts, Meta(description="Path to the text with conflict markers")]
    request: MergeRequest | None


class MergeRequestInput(Input):
    branch: Text
    title: Annotated[str, Meta(min_length=1, max_length=200, pattern=r"\S")]
    description: str = ""


class MergeRequestText(Output):
    title: str
    description: str


class Upload(Output):
    name: str
    size: int


class UploadList(Output):
    files: list[Upload]


class UploadInput(msgspec.Struct):
    file: UploadFile


class UploadCreated(Output):
    name: str


class UploadDelete(Input):
    name: Text
