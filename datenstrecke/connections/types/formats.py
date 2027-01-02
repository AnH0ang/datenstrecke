"""The file formats, and which one a file has."""

from pathlib import PurePosixPath
from typing import Literal

from datenstrecke.connections.types.csv_format import CsvFormat
from datenstrecke.connections.types.excel_format import ExcelFormat
from datenstrecke.connections.types.file_format import Format, WholeFormat
from datenstrecke.core.exceptions import DefinitionError

type FormatName = Literal[
    "parquet", "csv", "ndjson", "ipc", "delta", "iceberg", "lance", "lines", "json", "excel", "ods", "avro"
]

FORMATS = [
    Format("parquet", (".parquet", ".pq")),
    CsvFormat("csv", (".csv",)),
    CsvFormat("csv", (".tsv",), defaults={"separator": "\t"}),
    Format("ndjson", (".ndjson", ".jsonl")),
    Format("ipc", (".arrow", ".ipc", ".feather")),
    Format("delta", folder=True),
    # Only a catalog can say which files are the table after a write. That is the connection `iceberg`.
    Format("iceberg", read_only=True, folder=True),
    Format("lance", (".lance",), folder=True),
    Format("lines", (".txt", ".log")),
    WholeFormat("json", (".json",)),
    ExcelFormat("excel", (".xlsx", ".xls")),
    WholeFormat("ods", (".ods",)),
    WholeFormat("avro", (".avro",)),
]


def format_known(path: str, name: str | None = None) -> Format | None:
    """The named format, or the one that the file extension stands for."""
    suffix = PurePosixPath(path).suffix.lower()
    fits = [known for known in FORMATS if name in (None, known.name)]
    return next((known for known in fits if suffix in known.suffixes), fits[0] if name else None)


def format_of(path: str, name: str | None = None) -> Format:
    if found := format_known(path, name):
        return found
    raise DefinitionError(f"Cannot tell the format of {path}. Set `format`", field="format")
