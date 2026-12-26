from abc import ABC, abstractmethod
from typing import Any, ClassVar, Literal

import polars as pl
from pydantic import BaseModel

from datenstrecke.engine.family import Family


class Target(BaseModel):
    """A place inside a connection, with its variables already filled in."""

    path: str | None = None
    table: str | None = None
    query: str | None = None
    format: str | None = None
    options: dict[str, Any] = {}
    mode: Literal["replace", "append", "merge"] = "replace"
    keys: list[str] = []

    def label(self) -> str:
        return self.path or self.table or "query"


class Entry(BaseModel):
    name: str
    path: str
    kind: Literal["directory", "file", "table"]
    size: int | None = None


class Connection(Family, ABC):
    """A named external store or database. Secrets are fields that never leave the server."""

    registry: ClassVar[dict[str, type[Family]]] = {}
    secrets: ClassVar[tuple[str, ...]] = ()
    kind: ClassVar[Literal["files", "database"]] = "files"
    type: str

    @classmethod
    def tag(cls) -> str:
        return cls.model_fields["type"].default

    @staticmethod
    def tag_of(value: Any) -> str | None:
        return value.get("type") if isinstance(value, dict) else getattr(value, "type", None)

    @abstractmethod
    def identity(self) -> str:
        """Where it points, without secrets. Part of the fingerprint of sources and sinks."""

    @abstractmethod
    def scan(self, target: Target) -> pl.LazyFrame: ...

    @abstractmethod
    def sink(self, frame: pl.LazyFrame, target: Target) -> None: ...

    @abstractmethod
    def state(self, target: Target) -> str:
        """Changes when the data at the target changes."""

    @abstractmethod
    def browse(self, prefix: str = "") -> list[Entry]: ...
