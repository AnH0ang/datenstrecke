"""What every connection that holds files has in common. They differ in their address and credentials."""

from abc import abstractmethod
from collections.abc import Mapping
from pathlib import PurePosixPath
from typing import Any, cast

import fsspec
import polars as pl

from datenstrecke.connections.types.base import BaseConnection, Entry
from datenstrecke.connections.types.file_format import Format, Options, Storage, files_at
from datenstrecke.connections.types.formats import format_of
from datenstrecke.connections.types.inside import leaves
from datenstrecke.connections.types.place import Place
from datenstrecke.core.exceptions import DefinitionError
from datenstrecke.core.hashing import digest


class BaseFileConnection(BaseConnection):
    @abstractmethod
    def base(self) -> str:
        """The URL or directory that paths are relative to."""

    def storage(self) -> Storage:
        return Storage()

    def identity(self) -> str:
        return self.base()

    def locate(self, path: str) -> str:
        if path.startswith("/") or leaves(path):
            raise DefinitionError(f"{path} must stay inside the connection", field="path")
        return f"{self.base().rstrip('/')}/{path}"

    def filesystem(self) -> tuple[fsspec.AbstractFileSystem, str]:
        """The file system, and the base as the file system writes it."""
        return fsspec.core.url_to_fs(self.base(), **self.storage().fsspec)

    def scan(self, place: Place) -> pl.LazyFrame:
        if not place.path:
            raise DefinitionError(f"A {self.type} connection reads a path", field="path")
        path, found = self.locate(place.path), format_of(place.path, place.format)
        if not self.listing(place.path):
            raise DefinitionError(f"No file at {place.path}", field="path", code="missing_source")
        frame = found.scan(path, place.options, self.storage(), place.file_column)
        return self.named(frame, place.file_column) if place.file_column else frame

    def versions(self, place: Place) -> dict[str, str]:
        """Every file at a place, as its path in the connection, with what changes when the file does."""
        return {self.relative(name): version for name, version in self.listing(place.path or "")}

    def scan_each(self, place: Place, paths: list[str], types: Mapping[str, Any]) -> pl.LazyFrame:
        """Only the files at a place that are named, in this order. Their rows say in `file_column` where they are
        from. `types` are the ones that the columns are to have, where the files don't say."""
        assert place.file_column
        found = format_of(place.path or "", place.format)
        if found.folder:
            # It refuses to name the files.
            return self.scan(place)
        located = [self.locate(path) for path in paths]
        frame = found.scan_each(located, place.options, self.storage(), place.file_column, types)
        return self.named(frame, place.file_column)

    def named(self, frame: pl.LazyFrame, column: str) -> pl.LazyFrame:
        """The files as paths in the connection, because its address differs between prod and the branches."""
        for base in {self.base(), self.filesystem()[1]}:
            frame = frame.with_columns(pl.col(column).str.strip_prefix(f"{base.rstrip('/')}/"))
        return frame

    def sink(self, frame: pl.LazyFrame, place: Place) -> None:
        if not place.path:
            raise DefinitionError(f"A {self.type} connection writes to a path", field="path")
        path, found = self.locate(place.path), format_of(place.path, place.format)
        if not found.writable:
            raise DefinitionError(f"{found.name} files can be read but not written", field="format")
        if found.name == "delta":
            self.sink_delta(frame, path, place)
        elif place.mode != "replace":
            raise DefinitionError(f"{place.mode} needs a delta table, not {found.name}", field="mode")
        else:
            self.filesystem()[0].makedirs(path.rsplit("/", 1)[0], exist_ok=True)
            self.put(frame, path, found, place.options)

    def put(self, frame: pl.LazyFrame, path: str, found: Format, options: Options) -> None:
        """Write one file. Its folder is there."""
        found.sink(frame, path, options, self.storage())

    def sink_delta(self, frame: pl.LazyFrame, path: str, place: Place) -> None:
        options: dict[str, Any] = {"storage_options": self.storage().polars}
        if place.mode == "merge" and self.listing(place.path or ""):
            matched = " AND ".join(f"source.{key} = target.{key}" for key in place.keys)
            merge = {"predicate": matched, "source_alias": "source", "target_alias": "target"}
            merger: Any = frame.sink_delta(path, mode="merge", delta_merge_options=merge, **options)
            merger.when_matched_update_all().when_not_matched_insert_all().execute()
        else:
            self.filesystem()[0].makedirs(path, exist_ok=True)
            mode = "overwrite" if place.mode == "replace" else "append"
            frame.sink_delta(path, mode=mode, **options, **place.options)

    def listing(self, path: str) -> list[tuple[str, str]]:
        """Every file at a path or pattern, with its size and its modification time or ETag."""
        return [
            (name, f"{info.get('size')}:{info.get('ETag') or info.get('etag') or info.get('mtime')}")
            for name, info in files_at(self.filesystem()[0], self.locate(path)).items()
        ]

    def relative(self, name: str) -> str:
        """A path in the connection, from the name that the file system has for it."""
        return name.rstrip("/").removeprefix(self.filesystem()[1].rstrip("/")).lstrip("/")

    def start(self, path: str, size: int | None) -> bytes:
        """The first bytes of a file, or all of them."""
        return cast(bytes, self.filesystem()[0].cat_file(self.locate(path), end=size))

    def exists(self, place: Place) -> bool:
        return bool(self.listing(place.path or ""))

    def settled(self, place: Place) -> bool:
        return place.format == "delta"

    def state(self, place: Place) -> str:
        path = place.path or ""
        if place.format == "delta":
            from deltalake import DeltaTable

            return f"version {DeltaTable(self.locate(path), storage_options=self.storage().polars).version()}"
        return digest(repr(self.listing(path)))

    def browse(self, prefix: str = "") -> list[Entry]:
        files, root = self.filesystem()[0], self.locate(prefix).rstrip("/")
        if not files.exists(root):
            return []
        entries = [
            Entry(
                name=PurePosixPath(info["name"]).name,
                path=self.relative(info["name"]),
                kind="directory" if info["type"] == "directory" else "file",
                size=info.get("size") if info["type"] == "file" else None,
            )
            for info in files.ls(root, detail=True)
        ]
        return sorted(entries, key=lambda entry: (entry.kind, entry.name))


def given(**options: Any) -> dict[str, Any]:
    """The options that have a value. The credentials of the machine stand in for the others."""
    return {name: value for name, value in options.items() if value}
