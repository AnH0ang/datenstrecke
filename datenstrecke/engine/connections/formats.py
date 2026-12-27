"""The file formats: how Polars reads and writes each of them."""

from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any, Literal

import fsspec
import polars as pl

from datenstrecke.engine.errors import DefinitionError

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

    @property
    def writable(self) -> bool:
        return not self.read_only and hasattr(pl.LazyFrame, f"sink_{self.name}")

    def scan(self, path: str, options: Options, storage: Storage) -> pl.LazyFrame:
        return getattr(pl, f"scan_{self.name}")(path, storage_options=storage.polars, **options)

    def sink(self, frame: pl.LazyFrame, path: str, options: Options, storage: Storage) -> None:
        getattr(frame, f"sink_{self.name}")(path, storage_options=storage.polars, **options)


class WholeFormat(Format):
    """A format that is read and written in one piece, through functions such as `read_json` and `write_json`."""

    @property
    def writable(self) -> bool:
        return hasattr(pl.DataFrame, f"write_{self.name}")

    def scan(self, path: str, options: Options, storage: Storage) -> pl.LazyFrame:
        content = fsspec.core.url_to_fs(path, **storage.fsspec)[0].cat_file(path)
        return getattr(pl, f"read_{self.name}")(content, **options).lazy()

    def sink(self, frame: pl.LazyFrame, path: str, options: Options, storage: Storage) -> None:
        with fsspec.core.url_to_fs(path, **storage.fsspec)[0].open(path, "wb") as file:
            getattr(frame.collect(), f"write_{self.name}")(file, **options)


FORMATS = [
    Format("parquet", (".parquet", ".pq")),
    Format("csv", (".csv", ".tsv")),
    Format("ndjson", (".ndjson", ".jsonl")),
    Format("ipc", (".arrow", ".ipc", ".feather")),
    Format("delta"),
    # Only a catalog can say which files are the table after a write. That is the connection `iceberg`.
    Format("iceberg", read_only=True),
    Format("lance", (".lance",)),
    Format("lines", (".txt", ".log")),
    WholeFormat("json", (".json",)),
    WholeFormat("excel", (".xlsx", ".xls")),
    WholeFormat("ods", (".ods",)),
    WholeFormat("avro", (".avro",)),
]


def format_of(path: str, name: str | None = None) -> Format:
    """The named format, or the one that the file extension stands for."""
    suffix = PurePosixPath(path).suffix.lower()
    for known in FORMATS:
        if known.name == name or (name is None and suffix in known.suffixes):
            return known
    raise DefinitionError(f"Cannot tell the format of {path}. Set `format`", field="format")
