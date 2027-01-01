"""The rows of a snapshot as a file to download."""

import tempfile
from collections.abc import Iterator
from typing import Any

import polars as pl
import xlsxwriter
from django.utils.translation import gettext_noop as _

from datenstrecke.core.exceptions import ApplicationError
from datenstrecke.integrations.store import store_open
from datenstrecke.projects.models import Project
from datenstrecke.runs.selectors.snapshots import snapshot_current, snapshot_get
from datenstrecke.snapshots.manifest import Manifest
from datenstrecke.snapshots.store import Store

EXPORTS = {
    "parquet": "application/vnd.apache.parquet",
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
"""The files that a snapshot can be downloaded as, by the ending of their name."""
BATCH = 50_000
SHEET_ROWS = 1_048_575
"""Rows that fit on a sheet of Excel below the header."""
CELL_TEXT = 32_767
"""Characters that fit into a cell of Excel."""
CELL_WIDTH = 60
"""Characters of the widest column. Longer texts are cut off in the view, and not in the cell."""
MEASURED = 1_000
"""How many rows say how wide the columns are."""
TIMES: dict[type[pl.DataType], str] = {
    pl.Date: "yyyy-mm-dd",
    pl.Datetime: "yyyy-mm-dd hh:mm:ss",
    pl.Time: "hh:mm:ss",
    pl.Duration: "[h]:mm:ss",
}


def snapshot_export(
    *, project: Project, environment: str, node: str, ending: str, fingerprint: str = "", decimal_comma: bool = False
) -> Iterator[bytes]:
    """The current snapshot, or an older one, in pieces, so that its size does not matter."""
    if fingerprint:
        snapshot = snapshot_get(project=project, environment=environment, node=node, fingerprint=fingerprint)
    else:
        snapshot = snapshot_current(project=project, environment=environment, node=node)
    if snapshot is None or not snapshot.manifest.get("output"):
        raise ApplicationError(
            _("{node} has no rows in {environment}"),
            code="no_snapshot",
            values={"node": node, "environment": environment},
        )
    store, manifest = store_open(project.folder), Manifest.model_validate(snapshot.manifest)
    return rows_export(
        store=store, path=store.rows_path(manifest), name=node, ending=ending, decimal_comma=decimal_comma
    )


def rows_export(*, store: Store, path: str, name: str, ending: str, decimal_comma: bool = False) -> Iterator[bytes]:
    """A Parquet file of the store in pieces, as another kind of file. `decimal_comma` is only for CSV."""
    # These are generators, so an error has to come before the answer has started.
    rows = pl.scan_parquet(store.location(path))
    if ending == "csv":
        return csv_chunks(flat(rows), decimal_comma=decimal_comma)
    if ending == "xlsx":
        total = rows.select(pl.len()).collect().item()
        if total > SHEET_ROWS:
            raise ApplicationError(
                _("{name} has {total:,} rows, and Excel takes {sheet_rows:,}. Download it as CSV or Parquet"),
                code="too_many_rows",
                values={"name": name, "total": total, "sheet_rows": SHEET_ROWS},
            )
        return xlsx_chunks(frame=flat(rows), name=name)
    return file_chunks(store.files.open(path, "rb"))


def flat(frame: pl.LazyFrame) -> pl.LazyFrame:
    """Lists and structs as JSON and bytes as Base64, because a cell holds one value."""
    schema = frame.collect_schema()
    nested = [
        # A list is JSON only as a part of a struct, `{"v":[1,2]}`, and the part is cut out of it.
        pl.struct(pl.col(name).alias("v")).struct.json_encode().str.slice(5).str.head(-1).alias(name)
        for name, dtype in schema.items()
        if dtype.is_nested()
    ]
    binary = [pl.col(name).bin.encode("base64") for name, dtype in schema.items() if dtype == pl.Binary]
    return frame.with_columns(nested + binary)


def file_chunks(file: Any) -> Iterator[bytes]:
    with file:
        while chunk := file.read(1024 * 1024):
            yield chunk


def csv_chunks(frame: pl.LazyFrame, *, decimal_comma: bool = False) -> Iterator[bytes]:
    """With `decimal_comma`, as Excel reads it where people write 1,5: it also wants a semicolon between the values, a
    mark for UTF-8, and a time without a `T`."""
    options: dict[str, Any] = {}
    if decimal_comma:
        options = {"separator": ";", "decimal_comma": True, "datetime_format": "%Y-%m-%d %H:%M:%S"}
    yield pl.DataFrame(schema=frame.collect_schema()).write_csv(include_bom=decimal_comma, **options).encode()
    for batch in frame.collect_batches(chunk_size=BATCH, maintain_order=True):
        yield batch.write_csv(include_header=False, **options).encode()


def xlsx_chunks(*, frame: pl.LazyFrame, name: str) -> Iterator[bytes]:
    """One sheet, written row by row to the disk, because Excel files are too large for the memory."""
    options = {
        "constant_memory": True,
        "remove_timezone": True,
        "nan_inf_to_errors": True,
        # Text from a dataset stays text, also when it looks like a formula.
        "strings_to_formulas": False,
        "strings_to_urls": False,
    }
    schema = frame.collect_schema()
    with tempfile.TemporaryFile() as file:
        book = xlsxwriter.Workbook(file, options)
        # The name of a sheet has 31 characters at most.
        sheet = book.add_worksheet(name[:31])
        sheet.freeze_panes(1, 0)
        sheet.write_row(0, 0, schema.names(), book.add_format({"bold": True}))
        # Excel stores a time as a number, which only a format turns back into a time.
        shown = {kind: book.add_format({"num_format": text}) for kind, text in TIMES.items()}
        formats = [shown.get(dtype.base_type()) for dtype in schema.dtypes()]
        texts = [pl.col(name).str.head(CELL_TEXT) for name, dtype in schema.items() if dtype == pl.String]
        # The button of the filter takes some room beside the name.
        widths, line = [len(name) + 3 for name in schema.names()], 0
        for batch in frame.with_columns(texts).collect_batches(chunk_size=BATCH, maintain_order=True):
            for values in batch.iter_rows():
                line += 1
                for column, value in enumerate(values):
                    if value is not None:
                        sheet.write(line, column, value, formats[column])
                        if line <= MEASURED:
                            widths[column] = max(widths[column], len(str(value)) + 1)
        for column, width in enumerate(widths):
            sheet.set_column(column, column, min(width, CELL_WIDTH))
        if widths:
            sheet.autofilter(0, 0, line, len(widths) - 1)
        book.close()
        file.seek(0)
        yield from file_chunks(file)
