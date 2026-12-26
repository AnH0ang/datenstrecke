"""Shared behaviour of every connection that holds files."""

import hashlib
from abc import abstractmethod
from pathlib import PurePosixPath
from typing import Any

import fsspec
import polars as pl

from datenstrecke.engine.connections.base import Connection, Entry, Target
from datenstrecke.engine.errors import DefinitionError, StepError
from datenstrecke.engine.formats import format_of

MERGE = {"predicate": "", "source_alias": "source", "target_alias": "target"}


class FileConnection(Connection):
    @abstractmethod
    def base(self) -> str:
        """The URL or directory that paths are relative to."""

    def storage(self) -> dict[str, Any]:
        """Options for Polars and for fsspec, which name the same credentials differently."""
        return {}

    def identity(self) -> str:
        return self.base()

    def locate(self, path: str) -> str:
        if ".." in PurePosixPath(path).parts or path.startswith("/"):
            raise DefinitionError(f"{path} must stay inside the connection", field="path")
        return f"{self.base().rstrip('/')}/{path}"

    def filesystem(self) -> fsspec.AbstractFileSystem:
        return fsspec.core.url_to_fs(self.base(), **self.storage().get("fsspec", {}))[0]

    def scan(self, target: Target) -> pl.LazyFrame:
        if not target.path:
            raise DefinitionError(f"A {self.type} connection reads a path", field="path")
        path = self.locate(target.path)
        name, entry = format_of(target.path, target.format)
        if name != "iceberg" and not self.listing(target):
            raise DefinitionError(f"No file at {target.path}", field="path", code="missing_source")
        return entry.scan(path, target.options, self.storage())

    def sink(self, frame: pl.LazyFrame, target: Target) -> None:
        if not target.path:
            raise DefinitionError(f"A {self.type} connection writes to a path", field="path")
        path = self.locate(target.path)
        name, entry = format_of(target.path, target.format)
        if entry.sink is None:
            raise DefinitionError(f"{name} files can be read but not written", field="format")
        if name == "delta":
            self.sink_delta(frame, path, target)
            return
        if target.mode != "replace":
            raise DefinitionError(f"{target.mode} needs a delta table, not {name}", field="mode")
        self.filesystem().makedirs(path.rsplit("/", 1)[0], exist_ok=True)
        entry.sink(frame, path, target.options, self.storage())

    def sink_delta(self, frame: pl.LazyFrame, path: str, target: Target) -> None:
        storage = self.storage().get("polars") or None
        exists = bool(self.listing(target))
        if target.mode == "merge" and exists:
            if not target.keys:
                raise DefinitionError("merge needs the key columns", field="keys")
            predicate = " AND ".join(f"source.{key} = target.{key}" for key in target.keys)
            merger = frame.sink_delta(
                path, mode="merge", storage_options=storage, delta_merge_options={**MERGE, "predicate": predicate}
            )
            if merger is None:
                raise StepError("The delta table returned no merge")
            merger.when_matched_update_all().when_not_matched_insert_all().execute()
            return
        self.filesystem().makedirs(path, exist_ok=True)
        mode = "append" if target.mode in ("append", "merge") else "overwrite"
        frame.sink_delta(path, mode=mode, storage_options=storage, **target.options)

    def listing(self, target: Target) -> list[tuple[str, str]]:
        """Every file of the target with its size and its modification time or ETag."""
        files, path = self.filesystem(), self.locate(target.path or "")
        found: Any = files.glob(path, detail=True) if any(sign in path for sign in "*?[") else {}
        if not found and files.exists(path):
            info = files.info(path)
            found = files.find(path, detail=True) if info["type"] == "directory" else {path: info}
        return sorted(
            (name, f"{info.get('size')}:{info.get('ETag') or info.get('etag') or info.get('mtime')}")
            for name, info in found.items()
            if info["type"] == "file"
        )

    def state(self, target: Target) -> str:
        if target.format == "delta":
            from deltalake import DeltaTable

            storage = self.storage().get("polars") or None
            return f"version {DeltaTable(self.locate(target.path or ''), storage_options=storage).version()}"
        return hashlib.blake2b(repr(self.listing(target)).encode(), digest_size=8).hexdigest()

    def browse(self, prefix: str = "") -> list[Entry]:
        files, root = self.filesystem(), self.locate(prefix).rstrip("/")
        if not files.exists(root):
            return []
        base = str(files._strip_protocol(self.base())).rstrip("/")
        entries = [
            Entry(
                name=info["name"].rstrip("/").rsplit("/", 1)[-1],
                path=info["name"].rstrip("/").removeprefix(base).lstrip("/"),
                kind="directory" if info["type"] == "directory" else "file",
                size=info.get("size") if info["type"] == "file" else None,
            )
            for info in files.ls(root, detail=True)
        ]
        return sorted(entries, key=lambda entry: (entry.kind, entry.name))
