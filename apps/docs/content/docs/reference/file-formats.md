---
title: "File formats"
description: "The file formats that an external dataset is read from and written to, and how a format is chosen."
---

An external dataset is read from files or written to a file, through a connection that holds files.
The format follows from the file extension. To choose it yourself, or for a format without an extension, set the `format` field of the dataset.

| Format | Extensions | Read | Write | Notes |
| --- | --- | --- | --- | --- |
| `parquet` | `.parquet`, `.pq` | Yes | Yes | |
| `csv` | `.csv`, `.tsv` | Yes | Yes | A tab stands between the values of a `.tsv` file, and a comma in any other one, unless `separator` says otherwise. |
| `ndjson` | `.ndjson`, `.jsonl` | Yes | Yes | One JSON document per line. |
| `ipc` | `.arrow`, `.ipc`, `.feather` | Yes | Yes | The Arrow IPC format. |
| `delta` | None | Yes | Yes | A Delta table. Set `format: delta`. Supports the modes `append` and `merge`. |
| `iceberg` | None | Yes | No | One version of an Iceberg table, from its metadata file. Set `format: iceberg`. To write a table, or to read its newest version, use an [`iceberg` connection](connections.md#iceberg). |
| `lance` | `.lance` | Yes | No | |
| `lines` | `.txt`, `.log` | Yes | No | One row per line of text. |
| `json` | `.json` | Yes | Yes | Read into memory as a whole. |
| `excel` | `.xlsx`, `.xls` | Yes | Yes | Read into memory as a whole. |
| `ods` | `.ods` | Yes | No | Read into memory as a whole. |
| `avro` | `.avro` | Yes | Yes | Read into memory as a whole. |

Formats without a note in the last column are scanned lazily: the engine reads only the columns and the rows that a build needs.

## Read several files

The `path` of a dataset that is read can name one file, a folder, or a pattern with `*`:

```yaml
datasets:
  events:
    connection: lake
    path: events/*.parquet
```

The dataset is stale when a file that matches is added, removed, or changed.

To keep the name of the file, name a column for it with `file_column`:

```yaml
datasets:
  events:
    connection: lake
    path: events/*.parquet
    file_column: source_file
```

Each row then has the path of its file in the connection, such as `events/2026-12-28.parquet`. That is the same path in `prod` and on a branch, wherever their folders are. A Delta, Iceberg, or Lance table doesn't have it, because its files are no concern of its readers.

### Read only the files that have changed

A dataset of files keeps no snapshot unless you ask for one, so each build reads all files again. If there are many of them, or if they're on a slow server, turn on `incremental`:

```yaml
datasets:
  events:
    connection: lake
    path: events/*.csv
    file_column: source_file
    incremental: true
```

In the Studio, turn on **Read only what has changed** in the form of the dataset.

A build then reads the files that are new or have changed, and takes the rows of all others from the last snapshot. The rows of a file that is gone are left out. The result is the same as after reading everything, also in the order of the rows. The page of the dataset shows how many files were read and kept, and the log of the run says so too.

- `file_column` is required, because it tells which rows belong to a file.
- The dataset keeps a snapshot, so `stored: false` doesn't go with it.
- A file counts as changed when its size, or its time or ETag, has changed.
- Everything is read when there's no snapshot yet, when `format`, `options`, or `file_column` changes, when a file brings other columns or a wider type, and when you force a build. So to read all files once more, [force a build](../operate/builds.mdx) of the dataset.
- Only the reading becomes shorter. The transforms after the dataset still work on all rows.
- A Delta, Iceberg, or Lance table can't have it.

### Types that differ between files

JSON, Excel, ODS, and Avro files can differ in their types. A column gets the type that holds the values of all of them, and is empty where a file lacks it.

## Pass options to the reader or writer

The `options` field of a dataset is passed to the Polars function that reads or writes the format:

```yaml
datasets:
  orders:
    connection: lake
    path: exports/orders.csv
    options:
      separator: ";"
      try_parse_dates: true
```

In the Studio, the two options that most files need have fields of their own: the **Delimiter** of a CSV file (`separator`), and the **Sheet** of an Excel or ODS file (`sheet_name`, or `worksheet` when it's written). Everything else is under **Other options**.

For the options of each format, see the [input and output reference of Polars](https://docs.pola.rs/api/python/stable/reference/io.html).

Excel needs the packages `fastexcel` to read and `xlsxwriter` to write. New projects have both. In an older project, add them to the [Python environment](../concepts/projects.md#the-python-environment) of the project.

## Related pages

- See the [dataset reference](datasets.md#external-datasets) for the fields of an external dataset.
- See the [connection reference](connections.md) for where files live.
