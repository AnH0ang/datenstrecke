---
title: "File formats"
description: "The file formats that source and sink nodes read and write, and how a format is chosen."
---

A `source` node reads files and a `sink` node writes them, through a connection that holds files.
The format follows from the file extension. To choose it yourself, or for a format without an extension, set the `format` field of the node.

| Format | Extensions | Read | Write | Notes |
| --- | --- | --- | --- | --- |
| `parquet` | `.parquet`, `.pq` | Yes | Yes | |
| `csv` | `.csv`, `.tsv` | Yes | Yes | |
| `ndjson` | `.ndjson`, `.jsonl` | Yes | Yes | One JSON document per line. |
| `ipc` | `.arrow`, `.ipc`, `.feather` | Yes | Yes | The Arrow IPC format. |
| `delta` | None | Yes | Yes | A Delta table. Set `format: delta`. Supports the `append` and `merge` modes of a sink. |
| `iceberg` | None | Yes | Yes | An Iceberg table. Set `format: iceberg`. |
| `lance` | `.lance` | Yes | No | |
| `lines` | `.txt`, `.log` | Yes | No | One row per line of text. |
| `json` | `.json` | Yes | Yes | Read into memory as a whole. |
| `excel` | `.xlsx`, `.xls` | Yes | Yes | Read into memory as a whole. |
| `ods` | `.ods` | Yes | No | Read into memory as a whole. |
| `avro` | `.avro` | Yes | Yes | Read into memory as a whole. |

Formats without a note in the last column are scanned lazily: the engine reads only the columns and the rows that a build needs.

## Read several files

A `path` can name one file, a folder, or a pattern with `*`:

```yaml
events:
  type: source
  connection: lake
  path: events/*.parquet
```

The source is stale when a file that matches is added, removed, or changed.

## Pass options to the reader or writer

The `options` field of a node is passed to the Polars function that reads or writes the format:

```yaml
orders:
  type: source
  connection: lake
  path: exports/orders.csv
  options:
    separator: ";"
    try_parse_dates: true
```

For the options of each format, see the [input and output reference of Polars](https://docs.pola.rs/api/python/stable/reference/io.html).

## Related pages

- See the [node reference](nodes.md#source) for the `source` and `sink` nodes.
- See the [connection reference](connections.md) for where files live.
