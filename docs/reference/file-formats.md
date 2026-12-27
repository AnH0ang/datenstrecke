---
title: "File formats"
description: "The file formats that an external data node is read from and written to, and how a format is chosen."
---

An external data node is read from files or written to a file, through a connection that holds files.
The format follows from the file extension. To choose it yourself, or for a format without an extension, set the `format` field of the data node.

| Format | Extensions | Read | Write | Notes |
| --- | --- | --- | --- | --- |
| `parquet` | `.parquet`, `.pq` | Yes | Yes | |
| `csv` | `.csv`, `.tsv` | Yes | Yes | |
| `ndjson` | `.ndjson`, `.jsonl` | Yes | Yes | One JSON document per line. |
| `ipc` | `.arrow`, `.ipc`, `.feather` | Yes | Yes | The Arrow IPC format. |
| `delta` | None | Yes | Yes | A Delta table. Set `format: delta`. Supports the modes `append` and `merge`. |
| `iceberg` | None | Yes | Yes | An Iceberg table. Set `format: iceberg`. |
| `lance` | `.lance` | Yes | No | |
| `lines` | `.txt`, `.log` | Yes | No | One row per line of text. |
| `json` | `.json` | Yes | Yes | Read into memory as a whole. |
| `excel` | `.xlsx`, `.xls` | Yes | Yes | Read into memory as a whole. |
| `ods` | `.ods` | Yes | No | Read into memory as a whole. |
| `avro` | `.avro` | Yes | Yes | Read into memory as a whole. |

Formats without a note in the last column are scanned lazily: the engine reads only the columns and the rows that a build needs.

## Read several files

The `path` of a data node that is read can name one file, a folder, or a pattern with `*`:

```yaml
data:
  events:
    connection: lake
    path: events/*.parquet
```

The data node is stale when a file that matches is added, removed, or changed.

## Pass options to the reader or writer

The `options` field of a data node is passed to the Polars function that reads or writes the format:

```yaml
data:
  orders:
    connection: lake
    path: exports/orders.csv
    options:
      separator: ";"
      try_parse_dates: true
```

For the options of each format, see the [input and output reference of Polars](https://docs.pola.rs/api/python/stable/reference/io.html).

## Related pages

- See the [data node reference](data-nodes.md#external-data-nodes) for the fields of an external data node.
- See the [connection reference](connections.md) for where files live.
