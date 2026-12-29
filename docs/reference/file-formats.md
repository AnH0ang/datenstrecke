---
title: "File formats"
description: "The file formats that an external dataset is read from and written to, and how a format is chosen."
---

An external dataset is read from files or written to a file, through a connection that holds files.
The format follows from the file extension. To choose it yourself, or for a format without an extension, set the `format` field of the dataset.

| Format | Extensions | Read | Write | Notes |
| --- | --- | --- | --- | --- |
| `parquet` | `.parquet`, `.pq` | Yes | Yes | |
| `csv` | `.csv`, `.tsv` | Yes | Yes | |
| `ndjson` | `.ndjson`, `.jsonl` | Yes | Yes | One JSON document per line. |
| `ipc` | `.arrow`, `.ipc`, `.feather` | Yes | Yes | The Arrow IPC format. |
| `delta` | None | Yes | Yes | A Delta table. Set `format: delta`. Supports the modes `append` and `merge`. [Needs Python](connections.md#types-that-need-python). |
| `iceberg` | None | Yes | No | One version of an Iceberg table, from its metadata file. Set `format: iceberg`. To write a table, or to read its newest version, use an [`iceberg` connection](connections.md#iceberg). Needs Python as well. |
| `lance` | `.lance` | Yes | No | Needs Python as well. |
| `lines` | `.txt`, `.log` | Yes | No | One row per line of text. |
| `json` | `.json` | Yes | Yes | Read into memory as a whole. |
| `excel` | `.xlsx`, `.xls` | Yes | Only `.xlsx` | Read into memory as a whole. |
| `ods` | `.ods` | Yes | No | Read into memory as a whole. |
| `avro` | `.avro` | Yes | Yes | Read into memory as a whole. |

The engine scans `parquet`, `csv`, `ndjson`, `ipc`, and `lines` lazily: it reads only the columns and the rows that a build needs.

## Read several files

The `path` of a dataset that is read can name one file, a folder, or a pattern with `*`:

```yaml
datasets:
  events:
    connection: lake
    path: events/*.parquet
```

A format that is read into memory as a whole takes a single file.

The dataset is stale when a file that matches is added, removed, or changed.

## Pass options to the reader or writer

The `options` field of a dataset holds settings of the format:

```yaml
datasets:
  orders:
    connection: lake
    path: exports/orders.csv
    options:
      separator: ";"
      try_parse_dates: true
```

The options have the names that Polars gives them. When a file is read, an option that isn't in the following table is an error, except for `ipc` and `avro`, which ignore all options.

| Format | Options to read | Options to write |
| --- | --- | --- |
| `csv` | `separator`, `quote_char`, `comment_prefix`, `has_header`, `skip_rows`, `skip_lines`, `skip_rows_after_header`, `null_values`, `missing_utf8_is_empty_string`, `encoding` (`utf8` or `utf8-lossy`), `decimal_comma`, `try_parse_dates`, `ignore_errors`, `truncate_ragged_lines`, `infer_schema`, `infer_schema_length`, `include_file_paths`, `n_rows` | `separator`, `quote_char`, `include_header`, `include_bom`, `null_value`, `decimal_comma`, `float_precision`, `date_format`, `datetime_format`, `time_format` |
| `parquet` | `hive_partitioning`, `missing_columns` (`raise` or `insert`), `include_file_paths` | None |
| `ndjson` | `infer_schema_length`, `ignore_errors`, `include_file_paths`, `n_rows` | None |
| `json` | `infer_schema_length` | None |
| `lines` | `name`, the name of the column. The default is `lines`. | |
| `excel`, `ods` | `sheet_name`, `sheet_id`, which counts from 1, and `has_header` | None |
| `ipc`, `avro` | None | None |
| `delta`, `iceberg`, `lance` | The arguments of `scan_delta`, `scan_iceberg`, or `scan_lance` in Polars | For `delta`, the arguments of `sink_delta` |

For what an option of the same name does, see the [input and output reference of Polars](https://docs.pola.rs/api/python/stable/reference/io.html).

## Related pages

- See the [dataset reference](datasets.md#external-datasets) for the fields of an external dataset.
- See the [connection reference](connections.md) for where files live.
