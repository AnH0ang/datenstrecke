"""The file formats: how Polars reads and writes each of them."""

from dataclasses import dataclass, field
from io import BytesIO
from pathlib import PurePosixPath
from typing import Any, Literal

import fsspec
import polars as pl

from datenstrecke.core.exceptions import DefinitionError

type FormatName = Literal[
    "parquet", "csv", "ndjson", "ipc", "delta", "iceberg", "lance", "lines", "json", "excel", "ods", "avro"
]
type Options = dict[str, Any]


@dataclass(frozen=True)
class Storage:
    """The credentials of an object store, under the names that Polars and fsspec have for them."""

    polars: Options | None = None
    fsspec: Options = field(default_factory=dict)


@dataclass(frozen=True)
class Format:
    """A format that Polars streams, through the functions that end in its name, such as `scan_csv` and `sink_csv`."""

    name: str
    suffixes: tuple[str, ...] = ()
    read_only: bool = False
    folder: bool = False
    """Whether a table is a folder of files that belong together, and not one file."""
    defaults: Options = field(default_factory=dict)
    """Options that the file extension stands for."""

    @property
    def writable(self) -> bool:
        return not self.read_only and hasattr(pl.LazyFrame, f"sink_{self.name}")

    def read(self, content: bytes, options: Options) -> pl.LazyFrame:
        """The rows of a file that is in memory."""
        return getattr(pl, f"scan_{self.name}")(content, **{**self.defaults, **options})

    def scan(self, path: str, options: Options, storage: Storage, file_column: str | None = None) -> pl.LazyFrame:
        """The rows of a file, a folder or a pattern. The column holds the address of the file of each row."""
        if file_column and self.folder:
            raise DefinitionError(f"{self.name} does not say which file a row comes from", field="file_column")
        named = {"include_file_paths": file_column} if file_column else {}
        options = {**self.defaults, **options, **named}
        return getattr(pl, f"scan_{self.name}")(path, storage_options=storage.polars, **options)

    def sink(self, frame: pl.LazyFrame, path: str, options: Options, storage: Storage) -> None:
        getattr(frame, f"sink_{self.name}")(path, storage_options=storage.polars, **{**self.defaults, **options})


class WholeFormat(Format):
    """A format that is read and written in one piece, through functions such as `read_json` and `write_json`."""

    @property
    def writable(self) -> bool:
        return hasattr(pl.DataFrame, f"write_{self.name}")

    def read(self, content: bytes, options: Options) -> pl.LazyFrame:
        return getattr(pl, f"read_{self.name}")(BytesIO(content), **options).lazy()

    def scan(self, path: str, options: Options, storage: Storage, file_column: str | None = None) -> pl.LazyFrame:
        """File by file. A column has the type that holds the values of all of them."""
        files, location = fsspec.core.url_to_fs(path, **storage.fsspec)
        frames = [
            (self.read(files.cat_file(name), options), [pl.lit(name).alias(file_column)] if file_column else [])
            for name, info in files_at(files, location).items()
        ]
        return pl.concat([frame.with_columns(column) for frame, column in frames], how="diagonal_relaxed")

    def sink(self, frame: pl.LazyFrame, path: str, options: Options, storage: Storage) -> None:
        with fsspec.core.url_to_fs(path, **storage.fsspec)[0].open(path, "wb") as file:
            getattr(frame.collect(), f"write_{self.name}")(file, **options)


FORMATS = [
    Format("parquet", (".parquet", ".pq")),
    Format("csv", (".csv",)),
    Format("csv", (".tsv",), defaults={"separator": "\t"}),
    Format("ndjson", (".ndjson", ".jsonl")),
    Format("ipc", (".arrow", ".ipc", ".feather")),
    Format("delta", folder=True),
    # Only a catalog can say which files are the table after a write. That is the connection `iceberg`.
    Format("iceberg", read_only=True, folder=True),
    Format("lance", (".lance",), folder=True),
    Format("lines", (".txt", ".log")),
    WholeFormat("json", (".json",)),
    WholeFormat("excel", (".xlsx", ".xls")),
    WholeFormat("ods", (".ods",)),
    WholeFormat("avro", (".avro",)),
]


def files_at(files: fsspec.AbstractFileSystem, location: str) -> dict[str, dict[str, Any]]:
    """Every file at a path, in a folder or behind a pattern, in the order of their names."""
    found: Any = files.glob(location, detail=True) if any(sign in location for sign in "*?[") else {}
    if not found and files.exists(location):
        info = files.info(location)
        found = files.find(location, detail=True) if info["type"] == "directory" else {location: info}
    return {name: info for name, info in sorted(found.items()) if info["type"] == "file"}


def format_known(path: str, name: str | None = None) -> Format | None:
    """The named format, or the one that the file extension stands for."""
    suffix = PurePosixPath(path).suffix.lower()
    fits = [known for known in FORMATS if name in (None, known.name)]
    return next((known for known in fits if suffix in known.suffixes), fits[0] if name else None)


def format_of(path: str, name: str | None = None) -> Format:
    if found := format_known(path, name):
        return found
    raise DefinitionError(f"Cannot tell the format of {path}. Set `format`", field="format")
