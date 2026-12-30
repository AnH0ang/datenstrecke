---
title: "Flows and nodes"
description: "A flow is a graph of datasets and transforms. Learn what each one is, how ports connect them, and how a flow file is written."
---

A flow is a YAML file in the `flows/` folder. It holds two kinds of nodes:

- A **dataset** is a named result: a table, a model, or an evaluation.
- A **transform** reads datasets and writes datasets.

A transform names what it reads and what it writes, and the graph follows from that.

## A flow file

The following flow reads two datasets from a connection, aggregates one of them, and joins the result to the other:

```yaml title="flows/features.yaml"
description: One row per customer, ready for training and scoring.

datasets:
  customers:
    connection: lake # (1)!
    path: crm/customers.parquet

  events:
    connection: lake
    path: events/*.parquet

  activity:
    description: Activity per customer since the training window opened.

  features:
    checks:
      - unique: [customer_id] # (2)!

transforms:
  summarize_activity:
    type: query
    inputs: {data: events}
    outputs: {data: activity}
    ops:
      - filter: ts >= ${params.train_start} # (3)!
      - group_by:
          by: [customer_id]
          agg:
            n_events: COUNT(*)
            spend: SUM(amount)

  join_features:
    type: query
    inputs: {data: customers, activity: activity}
    outputs: {data: features}
    ops:
      - join: {with: activity, on: [customer_id], how: left} # (4)!
```

1.  An external dataset. No transform writes it, so it's read [from the connection](#where-a-dataset-lives).
2.  A [check](../build/checks.md). If two rows have the same `customer_id`, the last good snapshot stays current.
3.  A [parameter](../build/parameters.md) of the project. A branch can have another value than `prod`.
4.  `activity` is the [port](#ports) of this transform, not the name of the dataset.

A flow file has four top-level fields: `description`, `datasets`, `transforms`, and `notes`, which holds [remarks for the canvas](#notes).
The key of each entry under `datasets` and `transforms` is the name of the node. A name uses lowercase letters, digits, and underscores, and starts with a letter.
Datasets and transforms share one set of names, so a dataset and a transform can't have the same one.

The `summarize_activity` transform reads `events` and writes `activity`. The `join_features` transform reads `customers` and `activity` and writes `features`. Nothing else connects them.

## Datasets

A dataset has a kind, which follows from what writes it:

| Kind | Holds | Comes from |
| --- | --- | --- |
| `table` | Rows. | A transform that gives rows, or a connection. |
| `model` | A fitted model. Each snapshot is a version. | A transform whose type starts with `train`, or a Python function that returns a model. |
| `evaluation` | The metrics of a model on labeled rows. | An `evaluate` transform. |

Naming a dataset in the `outputs` of a transform is enough to create it.
It needs an entry under `datasets` only when it has settings: a `description`, descriptions of its `columns`, a `group`, `checks`, `stored`, a place in a connection, or rows of its own.
In the example, `activity` has an entry for its description, and `features` for its check.

### Where a dataset lives

Without a `connection`, a dataset is a snapshot in the store of datenstrecke.
With a `connection` and one of `path`, `table`, `query`, or `request`, it's external: it lives in a bucket, a database, a web service, or a folder.

| An external dataset that | Is |
| --- | --- |
| No transform writes | Read from the connection. Files are scanned in place, and a database or a web service is read once per build. |
| A transform writes | First stored as a snapshot and checked, and only then written to the connection. |

In the example, `customers` and `events` are read from the `lake` connection. For a dataset that a transform writes to a connection, see [Evaluate and score](../models/evaluate-and-score.md#score-rows).

A small table needs no connection. With `values`, its rows stand in the flow file itself. See [Typed tables](../reference/datasets.md#typed-tables).

### Datasets without a snapshot

To keep no snapshot of a table, set `stored: false` on it.
The transforms that read it then read through it: its logic runs as a part of theirs.
Use it for an intermediate result that is cheap to compute and that nobody looks at.

## Transforms

Every transform has a `type`, `inputs`, and `outputs`. The Studio offers the same types when you add a transform, in the tabs **Steps and code**, **Rows**, **Combine**, **Reshape**, **Models**, and **Connections**.

![The picker of the Add button on the canvas, with a tab for each family of transforms](../images/add-node.png)

| Type | What it does | Inputs | Outputs |
| --- | --- | --- | --- |
| `query` | Transforms a table with an ordered list of [ops](../reference/ops.md), such as `filter`, `join`, and `group_by`. | `data`, and the tables that joins name | `data` |
| `sql` | Transforms data with one Polars SQL statement. | One for each table of the statement | `data` |
| `python` | Runs a Python function, which you write in the transform or in a file of the project. | The arguments of the function | The results of the function |
| `filter`, `sort`, `top`, `limit`, `sample`, `unique` | Choose or order rows. | `data` | `data`, and for a filter optionally `rest` |
| `group_by`, `window`, `pivot`, `unpivot`, `transpose`, `resample` | Aggregate and reshape a table. | `data` | `data` |
| `join`, `join_asof`, `join_fuzzy`, `join_near`, `join_area` | Join two tables by keys, by time, by similar texts, or by place. | `data` and `other` | `data`, and for a `join` optionally `unmatched` and `unmatched_other` |
| `concat` | Appends the rows of other tables. | `data`, and any others | `data` |
| `compare_rows` | Keeps the rows that another table has too, or lacks. | `data` and `other` | `data` |
| `split` | Divides rows into named parts, such as `train` and `test`. | `data` | One for each part |
| `train` | Fits a scikit-learn compatible model. | `data`, and optionally `validation` | `model` |
| `train_auto` | Compares several algorithms and fits the best one. | `data`, and optionally `validation` | `model` |
| `train_python` | Fits a model with a Python function of the project. | `data`, and optionally `validation` | `model` |
| `train_clusters` | Finds groups of similar rows. | `data` | `model` |
| `train_anomalies` | Learns what is usual, to find the rows that aren't. | `data` | `model` |
| `train_forecast` | Learns how series go on over time. | `data` | `model` |
| `predict` | Scores rows with a model. | `model` and `data` | `data` |
| `forecast` | Gives the next steps of each series. | `model` and `data`, and optionally `future` | `data` |
| `evaluate` | Measures a model on labeled rows. | `model` and `data` | `evaluation` |
| `sync` | Copies a table unchanged, to give it another place. | `data` | `data` |

For every field of every type, see the [transform reference](../reference/transforms.md).

Types such as `join` and `group_by` do the same as the op of that name in a `query` transform. See [Choose between a node and a step](../build/transform-data.md#choose-between-a-node-and-a-step).

## Ports

The keys of `inputs` and `outputs` are ports. A port is the name under which a transform knows a dataset, and each entry maps a port to a dataset:

```yaml
score_customers:
  type: predict
  inputs: {model: churn_model, data: features_binned}
  outputs: {data: churn_scores}
```

Most ports are fixed by the type of the transform: a `predict` transform has the inputs `model` and `data` and the output `data`.
A `query`, `concat`, `sql`, or `python` transform also takes inputs with ports that you name.

Nothing else in a transform names a dataset. Ops, SQL statements, and function arguments refer to ports:
the `join` op of `join_features` joins `with: activity`, which is the port `activity` of that transform.

A dataset is written by at most one transform, and any number of transforms can read it.

The check that runs on every edit reports a dataset that doesn't exist, a port that a transform doesn't have, a required input that is missing, and nodes that read each other in a cycle. It also checks the kind: the `model` input of a `predict` transform takes a model, and its `data` input takes a table.

## Settings that don't change the data

Besides the fields of its type and its ports, every transform accepts the following fields.
None of them is part of the fingerprint, so editing one doesn't cause a rebuild.

| Field | Default | Description |
| --- | --- | --- |
| `description` | | Markdown that the canvas and the search show. |
| `group` | | A label. The canvas draws a frame around the nodes that share it. A slash [puts it into another group](../build/edit-flows.md#group-nodes). |
| `rebuild` | | `explicit` runs the transform only when it, or one of its outputs, is a build target. `auto` runs it whenever it's stale. |
| `enabled` | `true` | `false` leaves the transform out of every build. What it wrote before stays, and what reads that goes on. |
| `pool` | `default` | The worker pool that runs the transform. See [Pools](../self-hosting/pools.md). |
| `timeout` | | The longest run time, such as `30m`. |
| `retries` | `2` | Extra attempts after an infrastructure failure. |

A transform that trains a model, such as `train` or `train_clusters`, behaves as if `rebuild` were `explicit` unless you set `rebuild: auto`, because training is expensive and a new model version is a decision.

The same holds for the `description`, the `columns`, the `group`, and the `checks` of a dataset. See [Check your data](../build/checks.md) and the [dataset reference](../reference/datasets.md).

## Notes

A note is a remark on the canvas. It has a name, a `text`, and optionally a `color`, which is `yellow`, `blue`, `green`, or `pink`:

```yaml
notes:
  weekdays:
    text: The day of the week explains most of the demand.
    near: baseline_model
    color: blue
```

With `near`, a note stands beside a dataset or a transform and follows it when it's renamed on the canvas. If the node doesn't exist, the check warns, but a build still runs.
A note has no coordinates, because no other part of a flow file has them.

## How the files are kept

The server stores YAML in one canonical style, so an edit on the canvas and an edit by hand give the same diff. Comments, the order of keys, and untouched lines survive.

A flow file is plain YAML with three restrictions: no anchors, no aliases, and no merge keys. Write each value out where it's used.

To format the files of a local project the same way, run `datenstrecke fmt`.

## Related pages

- See [Snapshots and builds](snapshots.md) for what happens when a flow runs.
- See [Edit a flow](../build/edit-flows.md) to change a flow in the Studio.
- See [Expressions](../reference/expressions.md) for the language of `filter`, `with_columns`, and checks.
