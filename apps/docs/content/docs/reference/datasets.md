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
| `description` | string | | [Markdown](../concepts/projects.md#describe-a-project), shown in the Studio and found by the search. |
| `columns` | mapping | | Descriptions of columns, by column name. |
| `owner` | string | | Who answers for the dataset: a person, a team, or an address. |
| `tags` | list | | Words to find the dataset by. |
| `trust` | `certified` or `deprecated` | | Whether others should build on the dataset. A certified one [loses no column](../operate/publish.md#certified-datasets) without a second person. The check warns about everything that reads a deprecated one. |
| `instead` | string | | The dataset to use in the place of this one. Needs `trust: deprecated`. |
| `shared` | list or `true` | | The projects that may read the snapshot in `prod`, or `true` for every project on the server. See [Datasets of other projects](#datasets-of-other-projects). |
| `max_age` | duration | | How old the snapshot in `prod` may get, such as `26h`. See [Highest age](#highest-age). |
| `group` | string | | Draws a frame around the nodes that share the value. `sales/cleaning` is the group `cleaning` in the group `sales`. |
| `checks` | list | | Assertions on a new snapshot. See the [check reference](checks.md). |
| `stored` | boolean | | `false` keeps no snapshot. See [Snapshots](#snapshots). |
| `values` | mapping | | The rows themselves, for a small table. See [Typed tables](#typed-tables). |
| `connection` | string | | The [connection](../manage/connections.md) that the dataset lives in, which makes it external. |
| `dataset` | string | | To read: a dataset that another project shares, as `PROJECT/DATASET`. See [Datasets of other projects](#datasets-of-other-projects). |
| `path` | string | | A file. To read, also a folder or a pattern such as `events/*.parquet`. |
| `table` | string | | A table of a database, or of an Iceberg catalog as `namespace.name`. In Google Sheets a tab, and in HubSpot an object such as `contacts`. |
| `query` | string | | To read: a query that runs in the database. |
| `request` | mapping | | To read: what to ask a web service for. See [Web services](#web-services). |
| `format` | string | | The [file format](file-formats.md). Inferred from the file extension if you leave it out. |
| `file_column` | string | | To read files: a new column with the file that each row comes from. See [Read several files](file-formats.md#read-several-files). |
| `incremental` | boolean | `false` | To read files: a build reads only the ones that are new or have changed. Needs `file_column`. See [Read only the files that have changed](file-formats.md#read-only-the-files-that-have-changed). |
| `options` | mapping | | Arguments for the Polars reader or writer, such as `separator` for CSV. See [File formats](file-formats.md#pass-options-to-the-reader-or-writer). |
| `refresh` | `always`, `never`, or a duration | `always` | To read from a database or a web service: how often the data counts as changed. |
| `mode` | `replace`, `append`, or `merge` | `replace` | How a transform writes the dataset to its connection. |
| `keys` | list | | The key columns for `merge`. |

The fields from `path` to `keys` need a `connection`.
None of `description`, `columns`, `owner`, `tags`, `trust`, `instead`, `shared`, `max_age`, `incremental`, `group`, and `checks` is part of a fingerprint, so changing one rebuilds nothing.

A duration is a whole number with a unit: `s`, `m`, `h`, `d`, or `w`. Examples: `90s`, `30m`, `2d`.

## Kinds

The kind of a dataset follows from the output port that writes it:

| Kind | Written by |
| --- | --- |
| `table` | The `data` output of a `query`, `sql`, `predict`, or `sync` transform, any output of one that is a single op such as `join`, a part of a `split` transform, or a Python function that returns a frame. A dataset that is read from a connection is a table too, and so is a typed one. |
| `model` | The `model` output of a transform that trains one, such as `train`, or a Python function that returns a `Model`. |
| `evaluation` | The `evaluation` output of an `evaluate` transform. |

An input port takes one kind. The check reports a dataset of the wrong kind, such as a table on the `model` input of a `predict` transform.

## Snapshots

A dataset without a `connection` is a snapshot in the store. Whether a dataset keeps a snapshot depends on where it comes from:

| The dataset is | Keeps a snapshot |
| --- | --- |
| A table that a transform writes | Yes, unless you set `stored: false`. |
| A model or an evaluation | Always. |
| Written by a transform to a connection | Always. The snapshot is what is written to the connection. |
| Read from files | No. The files are scanned in place. To keep a copy, set `stored: true`. With `incremental: true`, always. |
| A dataset of another project | No. The snapshot of the other project is read in place. To keep a copy, set `stored: true`. |
| Typed in | No. To run checks on it, set `stored: true`. |
| Read from a database, an Iceberg catalog, or a web service | Yes, so that every transform of a build sees the same rows. With `stored: false`, each transform that reads it runs the read itself. |

A dataset with `stored: false` is computed as a part of the transforms that read it.
It can't have checks, because a check runs on a snapshot.

## Highest age

`max_age` is a promise about `prod`: the current snapshot of the dataset is at most this old.

```yaml
datasets:
  daily_sales:
    owner: Sales team
    max_age: 26h
```

The server looks at the clock every five minutes. If the snapshot is older, the Studio shows **Too old**, and the [notification](../operate/notifications.md#when-a-dataset-is-too-old) `dataset_outdated` goes to the channels of its rule. No build has to run for that.
Nothing is promised about a branch, so a dataset there is never too old. The command line doesn't look at the field.

The age counts from when the snapshot was built, and not from the newest row in it. To look at the rows, add a [`freshness`](checks.md#freshness) check.

Only a dataset that [keeps a snapshot](#snapshots) can have a `max_age`. For one that is read in place, such as a file, set `stored: true`, or give the field to a dataset that reads it. Otherwise the check reports an error.

## Datasets of other projects

With `shared`, a dataset can be read by other projects on the same server. With `dataset`, a dataset is one of another project:

```yaml title="sales: flows/orders.yaml"
datasets:
  orders_clean:
    shared: [finance, planning]
```

```yaml title="finance: flows/revenue.yaml"
datasets:
  orders:
    dataset: sales/orders_clean
```

- `shared` counts on `main`. It takes a table that keeps a snapshot, and whose `mode` is `replace`.
- `dataset` reads the current snapshot in `prod` of the other project, on every branch. It needs no `connection` and doesn't go with any other field from `connection` to `keys`. No transform can write it.
- The fingerprint of the snapshot is the source part of the fingerprint. So what reads the dataset is stale when the other project has a new snapshot.
- `max_age` works without `stored: true`. The age is the one of the snapshot in the other project.

See [Share data between projects](../operate/share-data.md) for who sees the rows, and for what happens when the dataset changes.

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

A dataset with a `connection` is external. Give exactly one of `path`, `table`, `query`, or `request`.
A `path`, a `query`, and a `request` can use `${params.NAME}` and `${run.date}`.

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

A dataset that is read from a database, a web service, Google Sheets, or HubSpot is read once per build. Because datenstrecke can't see whether a table changed, `refresh` decides:

| Value | The dataset is stale |
| --- | --- |
| `always` | On every build. |
| `never` | Only when its place changes, or when you force the build. |
| A duration, such as `1h` | When the interval has passed. |

### Web services

With a [`rest` connection](connections.md#rest), a dataset gives a `request`:

```yaml
datasets:
  trips:
    connection: city
    request:
      path: trips
      params:
        since: ${run.date}
        status: [open, closed]
        per_page: 100
      rows: data.items
      pages: {type: number, param: page}

  districts:
    connection: city
    request: {path: exports/districts.csv}
```

| Field | Type | Description |
| --- | --- | --- |
| `path` | string | What comes after the address of the connection. Empty is the address itself. |
| `params` | mapping | The parameters of the address, which stand behind the `?`. A list sends a parameter several times, and `null` leaves it out. |
| `method` | `GET` or `POST` | The default is `GET`. A `POST` can have a `body`. See [Requests with a body](#requests-with-a-body). |
| `body` | mapping | For a `POST`: the values to send. |
| `encoding` | `json` or `form` | For a `POST`: whether the body is JSON, which is the default, or a form as a web page sends it. |
| `read_only` | boolean | For a `POST`: `true` says that it changes nothing in the service, so that a build may try it several times. |
| `rows` | string | Where the rows are in a JSON answer, such as `data.items`. A number chooses an element of a list, as in `results.0.rows`. Empty takes the whole answer. |
| `pages` | mapping | How to get at the next page. Without it, one answer holds everything. |

**Rows:** a list of objects gives one row for each object. A single object is one row, and a list of plain values becomes the column `value`. The type of a column follows from its values on all pages. A nested object becomes a struct, and a nested list a list.

**No rows:** an answer without rows, such as an empty list, is an empty table. Because it can't tell its columns, the dataset has them from its [`schema` check](checks.md#schema) and from its last snapshot. If there is neither, the build fails and asks for the check. A refusal of the service, an answer that isn't JSON, and one with an `error` in the place of the rows are errors, and never an empty table.

**Format:** JSON, unless `format`, the extension of the path, or the header `Content-Type` says something else. CSV works with pages as well. A file in any other [format](file-formats.md) that is a single file can be read by its address, such as `exports/stations.parquet`.

**Pages:** the `type` says how to go on.

| Type | The next page | Fields |
| --- | --- | --- |
| `number` | A parameter counts the pages, until one is empty or answers 404. | `param`, by default `page`. `start`, the number of the first page, by default `1`. |
| `offset` | A parameter says how many rows to skip, until a page is empty. | `param`, by default `offset`. |
| `cursor` | The answer holds a mark for the next page, or its address. The last page has none. | `cursor`, required: where the mark is, such as `meta.next`. `param`: the parameter that takes the mark. An address needs none. |
| `link` | The header `Link` holds the address of the next page. | |

Of a `POST`, the parameter can stand in the body: set `sent_in: body`. In a JSON body, `param: page.after` is the field `after` inside of `page`.

Ask for large pages with the parameter that the service has for it, such as `per_page`. Every type also has a `limit`, by default `1000`. If there are more pages, the build fails, so that no row gets lost without notice. It also fails when a page is the same as the one before, because the service then ignores the parameter.

**Changes:** `refresh` decides when the service is asked again. A file with an address is the exception: with `refresh: always`, the engine first asks whether it changed, if the server says so in the header `ETag` or `Last-Modified`.

#### Requests with a body

A search or a GraphQL service often wants a `POST`:

```yaml
datasets:
  open_orders:
    connection: shop
    request:
      method: POST
      path: graphql
      read_only: true
      body:
        query: |
          query ($since: Date!, $after: String) {
            orders(since: $since, after: $after) { nodes { id amount } pageInfo { endCursor } }
          }
        variables: {since: "${run.date}"}
      rows: data.orders.nodes
      pages: {type: cursor, cursor: data.orders.pageInfo.endCursor, param: variables.after, sent_in: body}
    checks:
      - schema: {id: Int64, amount: Float64}
```

A text in the `body` can use `${params.NAME}` and `${run.date}`. A value that is one variable and nothing else keeps its type, so `limit: ${params.limit}` sends a number.

A `POST` can also change something in the service, such as create an order. Nobody can see that from outside, so there are rules for it, whatever the request says about itself:

- **The connection has to allow it.** Set [`allow_post`](connections.md#rest) there. Without it, the check and the build refuse the dataset. So whoever answers for the connection decides, and not whoever writes the flow.
- **Only a build sends it.** The check takes the columns from the `schema` check and from the last snapshot, and a preview shows the last snapshot.
- **Try it** in the Studio sends it once. For that, you need the scopes of a build, `flow:run` and `connection:use`, besides `dataset:preview`. The [audit log](../manage/audit-log.md) says who did it.
- **It keeps a snapshot**, so `stored: false` is an error.

A build sends it once. If the service may have received it, an error is final, and the step has no further attempts. With `read_only: true`, you say that the request changes nothing. Then it's tried again as a `GET` is.

Don't put a secret into the body, because the flow file is in git. Secrets belong in the sign-in of the [connection](connections.md#rest).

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

Give a `path` or a `table`. A `query` and a `request` only read.
To write a dataset that already exists to another place, copy it with a [`sync` transform](transforms.md#sync).

The `mode` field says what happens to data that is already there. The modes depend on the place:

| Place | Modes |
| --- | --- |
| A file | `replace` |
| A Delta table, or a table of an Iceberg catalog | `replace`, `append`, and `merge`. A merge updates the rows with a matching key and inserts the others. |
| A tab in Google Sheets | `replace` and `append`. See [`google_sheets`](connections.md#google_sheets). |
| A database table | `replace`, `append`, and `merge`. See [Merging into a table](connections.md#merging-into-a-table) for how each database does it, and for the one that can't. |

With `append` or `merge`, the place holds more than the rows of the last build, and a snapshot holds one build.
A transform therefore can't read such a dataset.

The place of an external dataset is part of the fingerprint of the transform that writes it, so a new place is written by the next build.

## Related pages

- See the [transform reference](transforms.md) for what writes a dataset.
- See the [check reference](checks.md) for the `checks` field.
- See [Flows and nodes](../concepts/flows-and-nodes.md) for how datasets and transforms form a flow.
