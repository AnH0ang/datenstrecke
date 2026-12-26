---
title: "Nodes"
description: "Every field of every node type: source, query, sql, python, split, train, predict, evaluate, and sink."
---

A node is an entry under `nodes` in a flow file. Its `type` field decides which other fields it has.
A field that a node type doesn't know is an error. For a type or a node name that doesn't exist, the check suggests the closest match.

## Common fields

Every node accepts the following fields. None of them is part of the fingerprint, so changing one doesn't rebuild the node.

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `type` | string | | Required. The node type. |
| `description` | string | | Markdown, shown on the canvas and found by the search. |
| `columns` | mapping | | Descriptions of output columns, by column name. |
| `group` | string | | Draws a frame around the nodes that share the value. |
| `materialize` | boolean | | `false` inlines the node into the nodes that read it. |
| `rebuild` | `auto` or `explicit` | | `explicit` rebuilds the node only when it's a build target. |
| `checks` | list | | Assertions on the output. See the [check reference](checks.md). |
| `pool` | string | `default` | The worker pool that runs the node. |
| `timeout` | duration | | The longest run time, such as `30m`. |
| `retries` | integer | `2` | Extra attempts after an infrastructure failure. |

A duration is a whole number with a unit: `s`, `m`, `h`, `d`, or `w`. Examples: `90s`, `30m`, `2d`.

A reference to another node is its name, or `NAME.OUTPUT` for a node with several outputs.

## source

Reads external data through a [connection](../manage/connections.md).

```yaml
events:
  type: source
  connection: lake
  path: events/*.parquet
```

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `connection` | string | | Required. The connection to read through. |
| `path` | string | | A file, a folder, or a pattern such as `events/*.parquet`. |
| `table` | string | | A database table. |
| `query` | string | | A query that runs in the database. |
| `format` | string | | The [file format](file-formats.md). Inferred from the file extension if you leave it out. |
| `options` | mapping | | Arguments for the Polars reader, such as `separator` for CSV. |
| `refresh` | `always`, `never`, or a duration | `always` | For databases: how often the data counts as changed. |

Give exactly one of `path`, `table`, or `query`. A `path` and a `query` can use `${params.NAME}` and `${run.date}`.

A source that reads files stores no snapshot: the files are scanned in place, and the source is stale when the size or the modification time of a file changes. To store a copy, set `materialize: true`.

A source that reads a database is read once per build and stored, so every node of the build sees the same rows. Because datenstrecke can't see whether a table changed, `refresh` decides:

| Value | The source is stale |
| --- | --- |
| `always` | On every build. |
| `never` | Only when its definition changes, or when you force the build. |
| A duration, such as `1h` | When the interval has passed. |

## query

Transforms one input with an ordered list of ops.

```yaml
activity:
  type: query
  input: events
  ops:
    - filter: ts >= ${params.train_start}
    - group_by:
        by: [customer_id]
        agg: {n_events: COUNT(*)}
```

| Field | Type | Description |
| --- | --- | --- |
| `input` | reference | Required. The node to read. |
| `ops` | list | Required. The steps, applied in order. See the [op reference](ops.md). |

## sql

Transforms data with one Polars SQL statement.

```yaml
churn_by_plan:
  type: sql
  inputs: {f: features}
  query: |
    SELECT plan, COUNT(*) AS customers
    FROM f
    GROUP BY plan
```

| Field | Type | Description |
| --- | --- | --- |
| `inputs` | mapping | Required. Maps each table name of the query to a node. At least one entry. |
| `query` | string | Required. One Polars SQL statement. It can use `${params.NAME}` and `${run.date}`. |

## python

Runs a Python function of the project. See [Write a Python step](../build/python-steps.md).

```yaml
features_binned:
  type: python
  function: steps.features:bin_recency
  inputs: {features: features}
  params: {edges: [7, 30, 90]}
```

| Field | Type | Description |
| --- | --- | --- |
| `function` | string | Required. The module path and the function name, as `MODULE:FUNCTION`. |
| `inputs` | mapping | Maps each input argument of the function to a node. |
| `params` | mapping | The keyword arguments of the function. |

The outputs of the node follow from the return type of the function.

## split

Divides rows into named parts.

```yaml
split:
  type: split
  input: features_binned
  into: {train: 0.8, test: 0.2}
  by: [customer_id]
  seed: 7
```

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `input` | reference | | Required. The node to divide. |
| `into` | mapping | | Required. Maps each part name to its fraction. At least two parts, and the fractions sum to 1. |
| `by` | list | | Key columns. Rows with the same key land in the same part on every build. |
| `seed` | integer | `0` | Changes the assignment. |

Each part is an output: `split.train` and `split.test` in the example. Without `by`, rows are assigned by their position.

## train

Fits a model. See [Train a model](../models/train.md).

```yaml
churn_model:
  type: train
  input: split.train
  target: churned
  exclude: [customer_id]
  estimator: lightgbm.LGBMClassifier
  params: {n_estimators: 200, learning_rate: 0.05}
  validation: {holdout: 0.2}
```

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `input` | reference | | Required. The training dataset. |
| `target` | string | | Required. The label column. |
| `estimator` | string | | Required. The import path of a scikit-learn compatible class. |
| `features` | list | | Feature columns. Empty means every column except the target. |
| `exclude` | list | | Columns to leave out. Not together with `features`. |
| `params` | mapping | | Arguments for the class. |
| `validation` | mapping | `{holdout: 0.2}` | How the metrics are measured. |
| `tune` | mapping | | A hyperparameter search. |
| `metric` | string | `roc_auc` or `rmse` | The metric to optimize and to compare versions by. |
| `seed` | integer | `0` | The random seed. |

The `validation` field takes exactly one of the following:

| Field | Type | Description |
| --- | --- | --- |
| `holdout` | number between 0 and 1 | The share of rows to hold out. |
| `folds` | integer from 2 to 20 | The number of folds for cross-validation. |
| `input` | reference | Another dataset to measure on. |

The `tune` field takes the following:

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `trials` | integer | `20` | The number of combinations to try. |
| `timeout` | duration | | Stops the search after this time. |
| `space` | mapping | | Required. Maps each parameter to the values that it can take. |

Each entry of `space` takes exactly one of `int: [LOW, HIGH]`, `float: [LOW, HIGH]`, or `choice: [VALUES]`. Add `log: true` to sample a range on a logarithmic scale.

A `train` node is rebuilt only when it's a build target, unless you set `rebuild: auto`.

## predict

Scores rows with a model. Keeps the columns of the input and adds the prediction. See [Evaluate and score](../models/evaluate-and-score.md#score-rows).

| Field | Type | Description |
| --- | --- | --- |
| `model` | reference | Required. The model to use. |
| `input` | reference | Required. The rows to score. |

## evaluate

Measures a model on labeled rows. See [Evaluate and score](../models/evaluate-and-score.md#evaluate-a-model).

| Field | Type | Description |
| --- | --- | --- |
| `model` | reference | Required. The model to measure. |
| `input` | reference | Required. Rows with the true label. |

The output is a dataset with the columns `metric` and `value`.

## sink

Writes a dataset to a [connection](../manage/connections.md).

```yaml
scores_export:
  type: sink
  input: scores
  connection: warehouse
  path: ml/churn_scores.parquet
  mode: replace
```

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `input` | reference | | Required. The node to write. |
| `connection` | string | | Required. The connection to write through. |
| `path` | string | | The file to write. It can use `${params.NAME}` and `${run.date}`. |
| `table` | string | | The database table to write. |
| `format` | string | | The [file format](file-formats.md). Inferred from the file extension if you leave it out. |
| `options` | mapping | | Arguments for the Polars writer. |
| `mode` | `replace`, `append`, or `merge` | `replace` | What happens to data that is already there. |
| `keys` | list | | The key columns for `merge`. |

Give exactly one of `path` or `table`. The modes depend on the target:

| Target | Modes |
| --- | --- |
| A file | `replace` |
| A Delta table | `replace`, `append`, and `merge`. A merge updates the rows with a matching key and inserts the others. |
| A database table | `replace` and `append` |

A sink gives no dataset. Its result is a receipt with the connection, the target, the mode, and the number of rows, so no other node can read a sink.
