---
title: "Flows and nodes"
description: "A flow is a graph of nodes. Learn the node types, how references connect them, and how a flow file is written."
---

A flow is a YAML file in the `flows/` folder that holds a set of nodes.
Each node does one thing: it reads data, transforms it, trains a model, or writes a result.
A node names the nodes that it reads, and the graph follows from these references.

## A flow file

The following flow reads two sources, aggregates one of them, and joins the result to the other:

```yaml title="flows/features.yaml"
description: One row per customer, ready for training and scoring.

nodes:
  customers:
    type: source
    connection: lake
    path: crm/customers.parquet

  events:
    type: source
    connection: lake
    path: events/*.parquet

  activity:
    type: query
    description: Activity per customer since the training window opened.
    input: events
    ops:
      - filter: ts >= ${params.train_start}
      - group_by:
          by: [customer_id]
          agg:
            n_events: COUNT(*)
            spend: SUM(amount)

  features:
    type: query
    input: customers
    ops:
      - join: {with: activity, on: [customer_id], how: left}
    checks:
      - unique: [customer_id]
```

A flow file has two top-level fields: `description` and `nodes`.
The key of each entry under `nodes` is the name of the node. A name uses lowercase letters, digits, and underscores, and starts with a letter.

The `activity` node reads `events` because its `input` says so. The `features` node reads `customers` through `input` and `activity` through its `join` op. Nothing else connects them.

## Node types

Every node has a `type`. The Studio shows the same nine types when you click **Add node**.

![The Add node menu on the canvas with the nine node types from source to sink](../images/add-node.png)

| Type | What it does | Gives |
| --- | --- | --- |
| `source` | Reads files or a database table through a connection. | A dataset |
| `query` | Transforms data with an ordered list of [ops](../reference/ops.md), such as `filter`, `join`, and `group_by`. | A dataset |
| `sql` | Transforms data with one Polars SQL statement. | A dataset |
| `python` | Runs a Python function of the project. | Datasets or a model |
| `split` | Divides rows into named parts, such as `train` and `test`. | One dataset per part |
| `train` | Fits a scikit-learn compatible model. | A model |
| `predict` | Scores rows with a model. | A dataset |
| `evaluate` | Measures a model on labeled rows. | A dataset of metrics |
| `sink` | Writes a dataset to a connection. | A receipt |

For every field of every type, see the [node reference](../reference/nodes.md).

## References

A node refers to another node by its name.
If the other node has several outputs, add the output name after a dot:

```yaml
churn_model:
  type: train
  input: split.train      # The train part of the split node
```

The check that runs on every edit reports a reference that doesn't exist, an output that a node doesn't have, and nodes that read each other in a cycle. It also checks the kind: a `predict` node needs a model in `model` and a dataset in `input`.

## Fields that every node has

Besides the fields of its type, every node accepts the following fields.
None of them changes the data, so editing one doesn't cause a rebuild.

| Field | Default | Description |
| --- | --- | --- |
| `description` | | Markdown that the canvas and the search show. |
| `columns` | | Descriptions of output columns, by column name. |
| `group` | | A label. The canvas draws a frame around the nodes that share it. |
| `materialize` | | `false` inlines the node into the nodes that read it, so it stores no snapshot. |
| `rebuild` | | `explicit` rebuilds the node only when you name it as a build target. `auto` rebuilds it whenever it's stale. |
| `checks` | | Assertions on the output. See [Check your data](../build/checks.md). |
| `pool` | `default` | The worker pool that runs the node. See [Pools](../self-hosting/pools.md). |
| `timeout` | | The longest run time, such as `30m`. |
| `retries` | `2` | Extra attempts after an infrastructure failure. |

A `train` node behaves as if `rebuild` were `explicit` unless you set `rebuild: auto`, because training is expensive and a new model version is a decision.

## How the files are kept

The server stores YAML in one canonical style, so an edit on the canvas and an edit by hand give the same diff. Comments, the order of keys, and untouched lines survive.

A flow file is plain YAML with three restrictions: no anchors, no aliases, and no merge keys. Write each value out where it's used.

To format the files of a local project the same way, run `datenstrecke fmt`.

## Related pages

- See [Snapshots and builds](snapshots.md) for what happens when a flow runs.
- See [Edit a flow](../build/edit-flows.md) to change a flow in the Studio.
- See [Expressions](../reference/expressions.md) for the language of `filter`, `with_columns`, and checks.
