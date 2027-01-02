---
title: "File formats"
description: "The file formats that an external dataset is read from and written to, and how a format is chosen."
---

An external dataset is read from files or written to a file, through a connection that holds files.
The format follows from the file extension. To choose it yourself, or for a format without an extension, set the `format` field of the dataset.

| Format | Extensions | Read | Write | Notes |
| --- | --- | --- | --- | --- |
| `parquet` | `.parquet`, `.pq` | Yes | Yes | |
| `csv` | `.csv`, `.tsv` | Yes | Yes | A tab stands between the values of a `.tsv` file, and a comma in any other one, unless `separator` says otherwise. Other [encodings and numbers](#options-for-csv) can be read as well. |
| `ndjson` | `.ndjson`, `.jsonl` | Yes | Yes | One JSON document per line. |
| `ipc` | `.arrow`, `.ipc`, `.feather` | Yes | Yes | The Arrow IPC format. |
| `delta` | None | Yes | Yes | A Delta table. Set `format: delta`. Supports the modes `append` and `merge`. |
| `iceberg` | None | Yes | No | One version of an Iceberg table, from its metadata file. Set `format: iceberg`. To write a table, or to read its newest version, use an [`iceberg` connection](connections.md#iceberg). |
| `lance` | `.lance` | Yes | No | |
| `lines` | `.txt`, `.log` | Yes | No | One row per line of text. |
| `json` | `.json` | Yes | Yes | Read into memory as a whole. |
| `excel` | `.xlsx`, `.xls` | Yes | Yes | Read into memory as a whole. The table can be [anywhere on a sheet](#options-for-excel). |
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

In the Studio, the options that most files need have [fields of their own](../build/edit-flows.mdx#say-how-a-file-is-written). Everything else is under **Other options**.

For the options of each format, see the [input and output reference of Polars](https://docs.pola.rs/api/python/stable/reference/io.html). To read CSV and Excel files, datenstrecke adds the following.

### Options for CSV

```yaml
datasets:
  sales:
    connection: project
    path: sales.csv
    options:
      separator: ";"
      encoding: cp1252
      skip_lines: 3
      decimal_comma: true
      thousands: "."
      try_parse_dates: true
      schema_overrides: {postcode: String}
```

| Option | Description |
| --- | --- |
| `thousands` | The sign between the thousands: `.`, `,`, `'`, or a space. A text column becomes a column of numbers if its first rows hold only such numbers, in the same way as Polars tells the other types. With `decimal_comma`, `1.234,56` is a number, and without it, `1,234.56` is one. |
| `encoding` | Besides `utf8` and `utf8-lossy`, every [encoding of Python](https://docs.python.org/3/library/codecs.html#standard-encodings), such as `cp1252` for Windows or `utf-16`. A file in another encoding than UTF-8 is read into memory as a whole. |
| `schema_overrides` | The types of single columns, as names such as `String`. This also works for Excel. |

The others in the example are options of Polars: `skip_lines` leaves out titles above the header, and `try_parse_dates` reads dates such as `2026-12-31` and `31.12.2026`.

To write a CSV file that Excel opens well where people write `1,5`, set `separator: ";"`, `decimal_comma: true`, and `include_bom: true`.

### Options for Excel

| Option | Description |
| --- | --- |
| `range` | Where the table is, with its header. `A3` is the cell where the header starts, and the table goes on to the end of the sheet. `B4:H60` is all of it, and `B4:H` has a last column only. |

Excel needs the packages `fastexcel` to read and `xlsxwriter` to write. New projects have both. In an older project, add them to the [Python environment](../concepts/projects.md#the-python-environment) of the project.

## Related pages

- See the [dataset reference](datasets.md#external-datasets) for the fields of an external dataset.
- See the [connection reference](connections.md) for where files live.
