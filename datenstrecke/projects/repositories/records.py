from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class File:
    path: str
    hash: str
    size: int


@dataclass(frozen=True)
class Commit:
    id: str
    message: str
    author: str
    email: str
    committer: str
    """The address of the person who stands behind the author: for a service token, whoever made it."""
    created_at: datetime
    parents: list[str]


@dataclass(frozen=True)
class Branch:
    name: str
    commit: Commit
    ahead: int
    behind: int


@dataclass(frozen=True)
class Merged:
    commit: str | None
    conflicts: dict[str, str]
    """Path to the text with conflict markers."""
