"""Every connection that holds files. They share all behaviour, and differ in their address and credentials."""

import json
from abc import abstractmethod
from pathlib import PurePosixPath
from typing import Any, ClassVar, Literal

import fsspec
import polars as pl
from pydantic import Field

from datenstrecke.engine.connections.base import Connection, Entry, Place
from datenstrecke.engine.connections.formats import Storage, format_of
from datenstrecke.engine.errors import DefinitionError
from datenstrecke.engine.hashing import digest


class FileConnection(Connection):
    @abstractmethod
    def base(self) -> str:
        """The URL or directory that paths are relative to."""

    def storage(self) -> Storage:
        return Storage()

    def identity(self) -> str:
        return self.base()

    def locate(self, path: str) -> str:
        if ".." in PurePosixPath(path).parts or path.startswith("/"):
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
        return found.scan(path, place.options, self.storage())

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
            found.sink(frame, path, place.options, self.storage())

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
        files, location = self.filesystem()[0], self.locate(path)
        found: Any = files.glob(location, detail=True) if any(sign in location for sign in "*?[") else {}
        if not found and files.exists(location):
            info = files.info(location)
            found = files.find(location, detail=True) if info["type"] == "directory" else {location: info}
        return sorted(
            (name, f"{info.get('size')}:{info.get('ETag') or info.get('etag') or info.get('mtime')}")
            for name, info in found.items()
            if info["type"] == "file"
        )

    def state(self, place: Place) -> str:
        path = place.path or ""
        if place.format == "delta":
            from deltalake import DeltaTable

            return f"version {DeltaTable(self.locate(path), storage_options=self.storage().polars).version()}"
        return digest(repr(self.listing(path)))

    def browse(self, prefix: str = "") -> list[Entry]:
        (files, base), root = self.filesystem(), self.locate(prefix).rstrip("/")
        if not files.exists(root):
            return []
        entries = [
            Entry(
                name=PurePosixPath(info["name"]).name,
                path=info["name"].rstrip("/").removeprefix(base.rstrip("/")).lstrip("/"),
                kind="directory" if info["type"] == "directory" else "file",
                size=info.get("size") if info["type"] == "file" else None,
            )
            for info in files.ls(root, detail=True)
        ]
        return sorted(entries, key=lambda entry: (entry.kind, entry.name))


def given(**options: Any) -> dict[str, Any]:
    """The options that have a value. The credentials of the machine stand in for the others."""
    return {name: value for name, value in options.items() if value}


class Local(FileConnection):
    """A directory visible to the workers."""

    type: Literal["local"] = "local"
    root: str = Field(description="The directory")

    def base(self) -> str:
        return self.root


class S3(FileConnection):
    """Amazon S3, or any store that speaks its protocol."""

    secrets: ClassVar[tuple[str, ...]] = ("secret_access_key",)
    type: Literal["s3"] = "s3"
    bucket: str = Field(description="Bucket, with an optional prefix such as lake/raw")
    region: str = ""
    endpoint_url: str = Field(default="", description="Only for stores other than AWS")
    access_key_id: str = Field(default="", description="Empty uses the credentials of the machine")
    secret_access_key: str = ""

    def base(self) -> str:
        return f"s3://{self.bucket}"

    def identity(self) -> str:
        return f"{self.endpoint_url}|{self.base()}"

    def storage(self) -> Storage:
        return Storage(
            # None, unlike an empty mapping, makes Polars look for the credentials of the machine.
            polars=given(
                aws_access_key_id=self.access_key_id,
                aws_secret_access_key=self.secret_access_key,
                aws_region=self.region,
                aws_endpoint_url=self.endpoint_url,
            )
            or None,
            fsspec={
                **given(key=self.access_key_id, secret=self.secret_access_key),
                "client_kwargs": given(region_name=self.region, endpoint_url=self.endpoint_url),
            },
        )


class Gcs(FileConnection):
    """Google Cloud Storage."""

    secrets: ClassVar[tuple[str, ...]] = ("service_account_key",)
    type: Literal["gcs"] = "gcs"
    bucket: str = Field(description="Bucket, with an optional prefix")
    service_account_key: str = Field(default="", description="The JSON key. Empty uses the machine's credentials")

    def base(self) -> str:
        return f"gs://{self.bucket}"

    def storage(self) -> Storage:
        key = self.service_account_key
        return Storage({"google_service_account_key": key}, {"token": json.loads(key)}) if key else Storage()


class Azure(FileConnection):
    """Azure Blob Storage and Data Lake Storage."""

    secrets: ClassVar[tuple[str, ...]] = ("account_key",)
    type: Literal["azure"] = "azure"
    container: str = Field(description="Container, with an optional prefix")
    account_name: str
    account_key: str = Field(default="", description="Empty uses the credentials of the machine")

    def base(self) -> str:
        return f"az://{self.container}"

    def identity(self) -> str:
        return f"{self.account_name}|{self.base()}"

    def storage(self) -> Storage:
        options = given(account_name=self.account_name, account_key=self.account_key)
        return Storage(options, options)
