A flow is a YAML file in the `flows/` folder. It holds two kinds of nodes:

- A **dataset** is a named result: a table, a model, or an evaluation.
- A **transform** reads datasets and writes datasets.

A transform names what it reads and what it writes, and the graph follows from that.

## A flow file

The following flow reads two datasets from a connection, aggregates one of them, and joins the result to the other:

flows/features.yaml

```yaml
description: One row per customer, ready for training and scoring.

datasets:
  customers:
    connection: lake
    path: crm/customers.parquet

  events:
    connection: lake
    path: events/*.parquet

  activity:
    description: Activity per customer since the training window opened.

  features:
    checks:
      - unique: [customer_id]

transforms:
  summarize_activity:
    type: query
    inputs: {data: events}
    outputs: {data: activity}
    ops:
      - filter: ts >= ${params.train_start}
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
      - join: {with: activity, on: [customer_id], how: left}
```

A flow file has three top-level fields: `description`, `datasets`, and `transforms`. The key of each entry under `datasets` and `transforms` is the name of the node. A name uses lowercase letters, digits, and underscores, and starts with a letter. Datasets and transforms share one set of names, so a dataset and a transform can't have the same one.

The `summarize_activity` transform reads `events` and writes `activity`. The `join_features` transform reads `customers` and `activity` and writes `features`. Nothing else connects them.

## Datasets

A dataset has a kind, which follows from what writes it:

| Kind | Holds | Comes from |
| --- | --- | --- |
| `table` | Rows. | A transform that gives rows, or a connection. |
| `model` | A fitted model. Each snapshot is a version. | A `train` or `train_python` transform, or a Python function that returns a model. |
| `evaluation` | The metrics of a model on labeled rows. | An `evaluate` transform. |

Naming a dataset in the `outputs` of a transform is enough to create it. It needs an entry under `datasets` only when it has settings: a `description`, descriptions of its `columns`, a `group`, `checks`, `stored`, or a place in a connection. In the example, `activity` has an entry for its description, and `features` for its check.

### Where a dataset lives

Without a `connection`, a dataset is a snapshot in the store of datenstrecke. With a `connection` and one of `path`, `table`, or `query`, it's external: it lives in a bucket, a database, or a folder.

| An external dataset that | Is |
| --- | --- |
| No transform writes | Read from the connection. Files are scanned in place, and a database is read once per build. |
| A transform writes | First stored as a snapshot and checked, and only then written to the connection. |

In the example, `customers` and `events` are read from the `lake` connection. For a dataset that a transform writes to a connection, see [Evaluate and score](<https://anh0ang.github.io/datenstrecke/v0.2.0/models/evaluate-and-score/index.md#score-rows>).

### Datasets without a snapshot

To keep no snapshot of a table, set `stored: false` on it. The transforms that read it then read through it: its logic runs as a part of theirs. Use it for an intermediate result that is cheap to compute and that nobody looks at.

## Transforms

Every transform has a `type`, `inputs`, and `outputs`. The Studio offers the same nine types when you add a transform, in the tabs **Rows**, **Models**, and **Connections**.

[![The picker of the Add button on the canvas, with the tabs Suggested, Rows, Models, and Connections](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/add-node.png>)](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/add-node.png>)

| Type | What it does | Inputs | Outputs |
| --- | --- | --- | --- |
| `query` | Transforms a table with an ordered list of [ops](<https://anh0ang.github.io/datenstrecke/v0.2.0/reference/ops/index.md>), such as `filter`, `join`, and `group_by`. | `data`, and the tables that joins name | `data` |
| `sql` | Transforms data with one Polars SQL statement. | One for each table of the statement | `data` |
| `python` | Runs a Python function, which you write in the transform or in a file of the project. | The arguments of the function | The results of the function |
| `split` | Divides rows into named parts, such as `train` and `test`. | `data` | One for each part |
| `train` | Fits a scikit-learn compatible model. | `data`, and optionally `validation` | `model` |
| `train_python` | Fits a model with a Python function of the project. | `data`, and optionally `validation` | `model` |
| `predict` | Scores rows with a model. | `model` and `data` | `data` |
| `evaluate` | Measures a model on labeled rows. | `model` and `data` | `evaluation` |
| `sync` | Copies a table unchanged, to give it another place. | `data` | `data` |

For every field of every type, see the [transform reference](<https://anh0ang.github.io/datenstrecke/v0.2.0/reference/transforms/index.md>).

## Ports

The keys of `inputs` and `outputs` are ports. A port is the name under which a transform knows a dataset, and each entry maps a port to a dataset:

```yaml
score_customers:
  type: predict
  inputs: {model: churn_model, data: features_binned}
  outputs: {data: churn_scores}
```

Most ports are fixed by the type of the transform: a `predict` transform has the inputs `model` and `data` and the output `data`. A `query`, `sql`, or `python` transform also takes inputs with ports that you name.

Nothing else in a transform names a dataset. Ops, SQL statements, and function arguments refer to ports: the `join` op of `join_features` joins `with: activity`, which is the port `activity` of that transform.

A dataset is written by at most one transform, and any number of transforms can read it.

The check that runs on every edit reports a dataset that doesn't exist, a port that a transform doesn't have, a required input that is missing, and nodes that read each other in a cycle. It also checks the kind: the `model` input of a `predict` transform takes a model, and its `data` input takes a table.

## Settings that don't change the data

Besides the fields of its type and its ports, every transform accepts the following fields. None of them is part of the fingerprint, so editing one doesn't cause a rebuild.

| Field | Default | Description |
| --- | --- | --- |
| `description` |  | Markdown that the canvas and the search show. |
| `group` |  | A label. The canvas draws a frame around the nodes that share it. |
| `rebuild` |  | `explicit` runs the transform only when it, or one of its outputs, is a build target. `auto` runs it whenever it's stale. |
| `pool` | `default` | The worker pool that runs the transform. See [Pools](<https://anh0ang.github.io/datenstrecke/v0.2.0/self-hosting/pools/index.md>). |
| `timeout` |  | The longest run time, such as `30m`. |
| `retries` | `2` | Extra attempts after an infrastructure failure. |

A `train` or `train_python` transform behaves as if `rebuild` were `explicit` unless you set `rebuild: auto`, because training is expensive and a new model version is a decision.

The same holds for the `description`, the `columns`, the `group`, and the `checks` of a dataset. See [Check your data](<https://anh0ang.github.io/datenstrecke/v0.2.0/build/checks/index.md>) and the [dataset reference](<https://anh0ang.github.io/datenstrecke/v0.2.0/reference/datasets/index.md>).

## How the files are kept

The server stores YAML in one canonical style, so an edit on the canvas and an edit by hand give the same diff. Comments, the order of keys, and untouched lines survive.

A flow file is plain YAML with three restrictions: no anchors, no aliases, and no merge keys. Write each value out where it's used.

To format the files of a local project the same way, run `datenstrecke fmt`.

## Related pages

- See [Snapshots and builds](<https://anh0ang.github.io/datenstrecke/v0.2.0/concepts/snapshots/index.md>) for what happens when a flow runs.
- See [Edit a flow](<https://anh0ang.github.io/datenstrecke/v0.2.0/build/edit-flows/index.md>) to change a flow in the Studio.
- See [Expressions](<https://anh0ang.github.io/datenstrecke/v0.2.0/reference/expressions/index.md>) for the language of `filter`, `with_columns`, and checks.
