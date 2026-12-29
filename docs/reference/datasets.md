---
title: "Datasets"
description: "Every field of a dataset: its description, columns, and checks, whether it keeps a snapshot, where an external one lives, and tables that are typed in."
---

A dataset is a named result of a flow: a table, a model, or an evaluation.
It exists as soon as the `outputs` of a transform name it. It needs an entry under `datasets` in a flow file only when it has settings.
A field that a dataset doesn't know is an error.

```yaml title="flows/features.yaml"
datasets:
  events:
    connection: lake
    path: events/*.parquet

  features:
    description: One row per customer.
    columns:
      tenure_days: Days since the customer signed up.
    checks:
      - unique: [customer_id]
```

A dataset and a transform can't have the same name, and a name is used only once in a project.

## Fields

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `description` | string | | Markdown, shown on the canvas and found by the search. |
| `columns` | mapping | | Descriptions of columns, by column name. |
| `group` | string | | Draws a frame around the nodes that share the value. |
| `checks` | list | | Assertions on a new snapshot. See the [check reference](checks.md). |
| `stored` | boolean | | `false` keeps no snapshot. See [Snapshots](#snapshots). |
| `values` | mapping | | The rows themselves, for a small table. See [Typed tables](#typed-tables). |
| `connection` | string | | The [connection](../manage/connections.md) that the dataset lives in, which makes it external. |
| `path` | string | | A file. To read, also a folder or a pattern such as `events/*.parquet`. |
| `table` | string | | A table of a database, or of an Iceberg catalog as `namespace.name`. |
| `query` | string | | To read: a query that runs in the database. |
| `format` | string | | The [file format](file-formats.md). Inferred from the file extension if you leave it out. |
| `options` | mapping | | [Settings of the format](file-formats.md#pass-options-to-the-reader-or-writer), such as `separator` for CSV. |
| `refresh` | `always`, `never`, or a duration | `always` | To read from a database: how often the data counts as changed. |
| `mode` | `replace`, `append`, or `merge` | `replace` | How a transform writes the dataset to its connection. |
| `keys` | list | | The key columns for `merge`. |

The fields from `path` to `keys` need a `connection`.
None of `description`, `columns`, `group`, and `checks` is part of a fingerprint, so changing one rebuilds nothing.

A duration is a whole number with a unit: `s`, `m`, `h`, `d`, or `w`. Examples: `90s`, `30m`, `2d`.

## Kinds

The kind of a dataset follows from the output port that writes it:

| Kind | Written by |
| --- | --- |
| `table` | The `data` output of a `query`, `sql`, `predict`, or `sync` transform, any output of one that is a single op such as `join`, a part of a `split` transform, or a Python function that returns a frame. A dataset that is read from a connection is a table too, and so is a typed one. |
| `model` | The `model` output of a `train`, `train_auto`, or `train_python` transform, or a Python function that returns a `Model`. |
| `evaluation` | The `evaluation` output of an `evaluate` transform. |

An input port takes one kind. The check reports a dataset of the wrong kind, such as a table on the `model` input of a `predict` transform.

## Snapshots

A dataset without a `connection` is a snapshot in the store. Whether a dataset keeps a snapshot depends on where it comes from:

| The dataset is | Keeps a snapshot |
| --- | --- |
| A table that a transform writes | Yes, unless you set `stored: false`. |
| A model or an evaluation | Always. |
| Written by a transform to a connection | Always. The snapshot is what is written to the connection. |
| Read from files | No. The files are scanned in place. To keep a copy, set `stored: true`. |
| Typed in | No. To run checks on it, set `stored: true`. |
| Read from a database or an Iceberg catalog | Yes, so that every transform of a build sees the same rows. With `stored: false`, each transform that reads it runs the read itself. |

A dataset with `stored: false` is computed as a part of the transforms that read it.
It can't have checks, because a check runs on a snapshot.

## Typed tables

A dataset with `values` holds its rows in the flow file. Use it for a small table that somebody maintains by hand:

```yaml
datasets:
  repair_times:
    description: What the workshop plans for each fault.
    values:
      types: {fault: String, minutes: Int64}
      rows:
        - [brake, 20]
        - [chain, 35]
        - [light, null]
```

| Field | Type | Description |
| --- | --- | --- |
| `types` | mapping | Required. The columns in their order, each with its type: `String`, `Int64`, `Float64`, `Boolean`, `Date`, or `Datetime`. |
| `rows` | list | A list for each row, with one value per column. `null` is an empty cell. At most 1,000 rows. |

Write a date as `2026-12-26`, and a point in time as `2026-12-26 10:30`. Put a text that looks like a number in quotes, such as `"01067"`.
The check reports a row with the wrong number of values and a value that doesn't fit its type, with the line.

The rows are part of the fingerprint of what reads them, so a changed cell rebuilds what comes after it.
A typed table can't have a `connection`, and no transform can write it.

## External datasets

A dataset with a `connection` is external. Give exactly one of `path`, `table`, or `query`.
A `path` and a `query` can use `${params.NAME}` and `${run.date}`.

### Read from a connection

An external dataset that no transform writes is read from its connection.

```yaml
datasets:
  events:
    connection: lake
    path: events/*.parquet

  orders:
    connection: crm
    table: orders
    refresh: 1h
```

A dataset that is read from files is stale when a file that matches the path is added, removed, or changed in size or modification time.

A dataset that is read from an Iceberg catalog is stale when its table has a new snapshot or other columns.

A dataset that is read from a database is read once per build. Because datenstrecke can't see whether a table changed, `refresh` decides:

| Value | The dataset is stale |
| --- | --- |
| `always` | On every build. |
| `never` | Only when its place changes, or when you force the build. |
| A duration, such as `1h` | When the interval has passed. |

### Write to a connection

An external dataset that a transform writes is written to its connection as the last part of a build:

1. The transform runs, and the result is stored as a snapshot.
1. The checks of the dataset run on the snapshot.
1. If no blocking check fails and no approval is open, the snapshot is written to the connection, and the pointer moves.

```yaml
datasets:
  churn_scores:
    connection: warehouse
    path: ml/churn_scores.parquet

transforms:
  score_customers:
    type: predict
    inputs: {model: churn_model, data: features_binned}
    outputs: {data: churn_scores}
```

Give a `path` or a `table`. A `query` only reads.
To write a dataset that already exists to another place, copy it with a [`sync` transform](transforms.md#sync).

The `mode` field says what happens to data that is already there. The modes depend on the place:

| Place | Modes |
| --- | --- |
| A file | `replace` |
| A Delta table, or a table of an Iceberg catalog | `replace`, `append`, and `merge`. A merge updates the rows with a matching key and inserts the others. |
| A database table | `replace` and `append` |

With `append` or `merge`, the place holds more than the rows of the last build, and a snapshot holds one build.
A transform therefore can't read such a dataset.

The place of an external dataset is part of the fingerprint of the transform that writes it, so a new place is written by the next build.

## Related pages

- See the [transform reference](transforms.md) for what writes a dataset.
- See the [check reference](checks.md) for the `checks` field.
- See [Flows and nodes](../concepts/flows-and-nodes.md) for how datasets and transforms form a flow.
