"""One row per file format: how Polars reads it and writes it."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any, Literal

import fsspec
import polars as pl

from datenstrecke.engine.errors import DefinitionError

type Options = dict[str, Any]
type FormatName = Literal[
    "parquet", "csv", "ndjson", "ipc", "delta", "iceberg", "lance", "lines", "json", "excel", "ods", "avro"
]
type Reader = Callable[[str, Options, Options], pl.LazyFrame]
type Writer = Callable[[pl.LazyFrame, str, Options, Options], object]


@dataclass(frozen=True)
class Format:
    extensions: tuple[str, ...]
    scan: Reader
    sink: Writer | None = None


def opened(path: str, mode: str, storage: Options) -> Any:
    return fsspec.open(path, mode, **storage.get("fsspec", {}))


def lazy(function: Callable) -> Reader:
    return lambda path, options, storage: function(path, storage_options=storage.get("polars") or None, **options)


def streaming(method: str) -> Writer:
    def sink(frame: pl.LazyFrame, path: str, options: Options, storage: Options) -> object:
        return getattr(frame, method)(path, storage_options=storage.get("polars") or None, **options)

    return sink


def eager_read(function: Callable) -> Reader:
    def scan(path: str, options: Options, storage: Options) -> pl.LazyFrame:
        with opened(path, "rb", storage) as file:
            return function(file.read(), **options).lazy()

    return scan


def eager_write(method: str) -> Writer:
    def sink(frame: pl.LazyFrame, path: str, options: Options, storage: Options) -> object:
        with opened(path, "wb", storage) as file:
            return getattr(frame.collect(), method)(file, **options)

    return sink


FORMATS: dict[str, Format] = {
    "parquet": Format((".parquet", ".pq"), lazy(pl.scan_parquet), streaming("sink_parquet")),
    "csv": Format((".csv", ".tsv"), lazy(pl.scan_csv), streaming("sink_csv")),
    "ndjson": Format((".ndjson", ".jsonl"), lazy(pl.scan_ndjson), streaming("sink_ndjson")),
    "ipc": Format((".arrow", ".ipc", ".feather"), lazy(pl.scan_ipc), streaming("sink_ipc")),
    "delta": Format((), lazy(pl.scan_delta), streaming("sink_delta")),
    "iceberg": Format((), lazy(pl.scan_iceberg), streaming("sink_iceberg")),
    "lance": Format((".lance",), lazy(pl.scan_lance)),
    "lines": Format((".txt", ".log"), lazy(pl.scan_lines)),
    "json": Format((".json",), eager_read(pl.read_json), eager_write("write_json")),
    "excel": Format((".xlsx", ".xls"), eager_read(pl.read_excel), eager_write("write_excel")),
    "ods": Format((".ods",), eager_read(pl.read_ods)),
    "avro": Format((".avro",), eager_read(pl.read_avro), eager_write("write_avro")),
}


def format_of(path: str, name: str | None) -> tuple[str, Format]:
    """The named format, or the one that the file extension stands for."""
    if name:
        return name, FORMATS[name]
    suffix = PurePosixPath(path).suffix.lower()
    for key, entry in FORMATS.items():
        if suffix in entry.extensions:
            return key, entry
    raise DefinitionError(f"Cannot tell the format of {path}. Set `format`", field="format")
