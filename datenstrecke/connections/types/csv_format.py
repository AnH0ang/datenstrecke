"""CSV files. Polars streams them in UTF-8, and the rest of what programs write is added here."""

import codecs
from collections.abc import Mapping
from typing import Any

import polars as pl

from datenstrecke.connections.types.amounts import amounts_read
from datenstrecke.connections.types.file_format import Format, Options, Storage, WholeFormat, types_named
from datenstrecke.core.exceptions import DefinitionError

OWN = ("encoding", "thousands")
"""The options that Polars doesn't know, or not with every value."""


class CsvFormat(Format):
    def read(self, content: bytes, options: Options) -> pl.LazyFrame:
        if encoding := encoding_foreign(options):
            return WholeCsv(self.name, defaults=self.defaults).read(content, {**options, "encoding": encoding})
        return amounts_known(super().read(content, options_known(options)), options)

    def scan(self, path: str, options: Options, storage: Storage, file_column: str | None = None) -> pl.LazyFrame:
        if encoding_foreign(options):
            return WholeCsv(self.name, defaults=self.defaults).scan(path, options, storage, file_column)
        return amounts_known(super().scan(path, options_known(options), storage, file_column), options)

    def scan_each(
        self, paths: list[str], options: Options, storage: Storage, file_column: str, types: Mapping[str, Any]
    ) -> pl.LazyFrame:
        if encoding_foreign(options):
            return WholeCsv(self.name, defaults=self.defaults).scan_each(paths, options, storage, file_column, types)
        # Polars would refuse 1.234,50 in a column that it is told to read as a number.
        later: dict[Any, Any] = {
            name: kind for name, kind in types.items() if options.get("thousands") and kind == pl.Float64
        }
        known = {name: kind for name, kind in types.items() if name not in later}
        frame = super().scan_each(paths, options_known(options), storage, file_column, known)
        return amounts_known(frame, options).cast(later)


class WholeCsv(WholeFormat):
    """CSV in another encoding than UTF-8. Polars can't stream it, so it is read into memory as a whole."""

    def read(self, content: bytes, options: Options) -> pl.LazyFrame:
        encoding, rest = options["encoding"], {name: value for name, value in options.items() if name != "encoding"}
        try:
            text = content.decode(encoding)
        except UnicodeDecodeError as error:
            raise DefinitionError(f"The file is not written in {encoding}", field="options") from error
        return CsvFormat(self.name, defaults=self.defaults).read(text.encode(), rest)


def encoding_foreign(options: Options) -> str:
    """The encoding of the file, when it is another one than UTF-8."""
    encoding = str(options.get("encoding", "utf8"))
    if encoding == "utf8-lossy":
        return ""
    try:
        return "" if codecs.lookup(encoding).name in ("utf-8", "utf-8-sig") else encoding
    except LookupError as error:
        raise DefinitionError(f"There is no encoding {encoding}", field="options") from error


def options_known(options: Options) -> Options:
    """The options for Polars."""
    known = {name: value for name, value in types_named(options).items() if name not in OWN}
    return {**known, "encoding": "utf8-lossy"} if options.get("encoding") == "utf8-lossy" else known


def amounts_known(frame: pl.LazyFrame, options: Options) -> pl.LazyFrame:
    if not options.get("thousands"):
        return frame
    return amounts_read(
        frame,
        thousands=options["thousands"],
        decimal="," if options.get("decimal_comma") else ".",
        rows=options.get("infer_schema_length", 100),
        keep=list(options.get("schema_overrides", {})),
    )
