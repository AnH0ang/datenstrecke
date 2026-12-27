---
title: "Transforms"
description: "Every field and every port of every transform type: query, sql, python, split, train, predict, evaluate, and sync."
---

A transform is an entry under `transforms` in a flow file. It reads data nodes and writes data nodes.
Its `type` field decides which ports and which other fields it has.
A field that a transform type doesn't know is an error. For a type or a data node that doesn't exist, the check suggests the closest match. For a port that a type doesn't have, it lists the ports of the type.

## Common fields

Every transform accepts the following fields.

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `type` | string | | Required. The transform type. |
| `description` | string | | Markdown, shown on the canvas and found by the search. |
| `group` | string | | Draws a frame around the nodes that share the value. |
| `inputs` | mapping | | Maps each input port to the data node that it reads. |
| `outputs` | mapping | | Required. Maps each output port to the data node that it writes. At least one entry. |
| `rebuild` | `auto` or `explicit` | | `explicit` runs the transform only when it, or one of its outputs, is a build target. |
| `pool` | string | `default` | The worker pool that runs the transform. |
| `timeout` | duration | | The longest run time, such as `30m`. |
| `retries` | integer | `2` | Extra attempts after an infrastructure failure. |

None of `description`, `group`, `rebuild`, `pool`, `timeout`, and `retries` is part of the fingerprint, so changing one doesn't run the transform again.

A duration is a whole number with a unit: `s`, `m`, `h`, `d`, or `w`. Examples: `90s`, `30m`, `2d`.

## Ports

The keys of `inputs` and `outputs` are the ports of the transform, and the values are names of data nodes.
Nothing else in a transform names a data node: ops, SQL statements, and function arguments refer to ports.

| Type | Input ports | Output ports |
| --- | --- | --- |
| [`query`](#query) | `data`, and any others that you name | `data` |
| [`sql`](#sql) | Any that you name. At least one. | `data` |
| [`python`](#python) | The arguments of the function | The results of the function |
| [`split`](#split) | `data` | One for each part in `into` |
| [`train`](#train) | `data`, and optionally `validation` | `model` |
| [`predict`](#predict) | `model` and `data` | `data` |
| [`evaluate`](#evaluate) | `model` and `data` | `evaluation` |
| [`sync`](#sync) | `data` | `data` |

The following rules hold for every type:

- Every output port needs a data node, and every required input port too.
- An input port takes one kind: a dataset, or a model for the `model` inputs and for function arguments with the type `Model`.
- A data node is written by one transform only. Naming it in `outputs` creates it, so it needs no entry under `data`.
- A transform can't read a data node that is written with the mode `append` or `merge`. See [Write to a connection](data-nodes.md#write-to-a-connection).

## query

Transforms a dataset with an ordered list of ops.

```yaml
join_features:
  type: query
  inputs: {data: customers, activity: activity}
  outputs: {data: features}
  ops:
    - join: {with: activity, on: [customer_id], how: left}
    - drop: [email, signup_date]
```

| Port | Kind | Description |
| --- | --- | --- |
| Input `data` | Dataset | Required. The dataset that the ops start from. |
| Other inputs | Dataset | The datasets that `join`, `join_asof`, and `concat` ops refer to in `with`. You choose the port names. |
| Output `data` | Dataset | The result of the last op. |

| Field | Type | Description |
| --- | --- | --- |
| `ops` | list | Required. The ops, applied in order to the input `data`. See the [op reference](ops.md). |

## sql

Transforms data with one Polars SQL statement.

```yaml
rate_by_plan:
  type: sql
  inputs: {f: features}
  outputs: {data: churn_by_plan}
  query: |
    SELECT plan, COUNT(*) AS customers
    FROM f
    GROUP BY plan
```

| Port | Kind | Description |
| --- | --- | --- |
| Inputs | Dataset | At least one. Each port is a table name in the statement. |
| Output `data` | Dataset | The result of the statement. |

| Field | Type | Description |
| --- | --- | --- |
| `query` | string | Required. One Polars SQL statement. It can use `${params.NAME}` and `${run.date}`. |

## python

Runs a Python function of the project. See [Write a Python transform](../build/python-steps.md).

```yaml
bin_recency:
  type: python
  inputs: {features: features}
  outputs: {data: features_binned}
  function: steps.features:bin_recency
  params: {edges: [7, 30, 90]}
```

| Port | Kind | Description |
| --- | --- | --- |
| Inputs | Dataset or model | One for each argument of the function with the type `pl.LazyFrame`, `pl.DataFrame`, or `Model`. The port is the name of the argument. |
| Outputs | Dataset or model | A function that returns one result has one port: `data` for a frame, `model` for a `Model`. A function that returns a `TypedDict` has one port for each field. |

| Field | Type | Description |
| --- | --- | --- |
| `function` | string | Required. The module path and the function name, as `MODULE:FUNCTION`. |
| `params` | mapping | The keyword arguments of the function. A value can use `${params.NAME}` and `${run.date}`. |

## split

Divides rows into named parts.

```yaml
split_customers:
  type: split
  inputs: {data: features_binned}
  outputs: {train: churn_train, test: churn_test}
  into: {train: 0.8, test: 0.2}
  by: [customer_id]
  seed: 7
```

| Port | Kind | Description |
| --- | --- | --- |
| Input `data` | Dataset | Required. The dataset to divide. |
| Outputs | Dataset | One for each part in `into`. The port is the name of the part. |

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `into` | mapping | | Required. Maps each part name to its fraction. At least two parts, and the fractions sum to 1. |
| `by` | list | | Key columns. Rows with the same key land in the same part on every build. |
| `seed` | integer | `0` | Changes the assignment. |

Without `by`, rows are assigned by their position.

## train

Fits a model. See [Train a model](../models/train.md).

```yaml
train_churn:
  type: train
  inputs: {data: churn_train}
  outputs: {model: churn_model}
  target: churned
  exclude: [customer_id]
  estimator: lightgbm.LGBMClassifier
  params: {n_estimators: 200, learning_rate: 0.05}
  validation: {holdout: 0.2}
```

| Port | Kind | Description |
| --- | --- | --- |
| Input `data` | Dataset | Required. The training dataset. |
| Input `validation` | Dataset | Optional. A dataset that measures the model, in the place of the `validation` field. |
| Output `model` | Model | The fitted model. Each build is a version. |

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `target` | string | | Required. The label column. |
| `estimator` | string | | Required. The import path of a scikit-learn compatible class. |
| `features` | list | | Feature columns. Empty means every column except the target. |
| `exclude` | list | | Columns to leave out. Not together with `features`. |
| `params` | mapping | | Arguments for the class. |
| `validation` | mapping | `{holdout: 0.2}` | How the metrics are measured, when no dataset is on the input `validation`. |
| `tune` | mapping | | A hyperparameter search. |
| `metric` | string | `roc_auc` or `rmse` | The metric to optimize and to compare versions by. |
| `seed` | integer | `0` | The random seed. |

The `validation` field takes exactly one of the following:

| Field | Type | Description |
| --- | --- | --- |
| `holdout` | number between 0 and 1 | The share of rows to hold out. |
| `folds` | integer from 2 to 20 | The number of folds for cross-validation. |

Give the `validation` field or a dataset on the input `validation`, not both.

The `tune` field takes the following:

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `trials` | integer | `20` | The number of combinations to try. |
| `timeout` | duration | | Stops the search after this time. |
| `space` | mapping | | Required. Maps each parameter to the values that it can take. |

Each entry of `space` takes exactly one of `int: [LOW, HIGH]`, `float: [LOW, HIGH]`, or `choice: [VALUES]`. Add `log: true` to sample a range on a logarithmic scale.

A `train` transform runs only when it, or its model, is a build target, unless you set `rebuild: auto`.

## predict

Scores rows with a model. Keeps the columns of the input and adds the prediction. See [Evaluate and score](../models/evaluate-and-score.md#score-rows).

```yaml
score_customers:
  type: predict
  inputs: {model: churn_model, data: features_binned}
  outputs: {data: churn_scores}
```

| Port | Kind | Description |
| --- | --- | --- |
| Input `model` | Model | Required. The model to use. |
| Input `data` | Dataset | Required. The rows to score. |
| Output `data` | Dataset | The rows with the prediction. |

A `predict` transform has no fields of its own.

## evaluate

Measures a model on labeled rows. See [Evaluate and score](../models/evaluate-and-score.md#evaluate-a-model).

```yaml
evaluate_churn:
  type: evaluate
  inputs: {model: churn_model, data: churn_test}
  outputs: {evaluation: evaluation}
```

| Port | Kind | Description |
| --- | --- | --- |
| Input `model` | Model | Required. The model to measure. |
| Input `data` | Dataset | Required. Rows with the true label. |
| Output `evaluation` | Evaluation | The metrics, as a table with the columns `metric` and `value`, and the curves of the model page. |

An `evaluate` transform has no fields of its own.

## sync

Copies a dataset unchanged. Use it to give a dataset another place, such as a file in a connection.

```yaml
data:
  features_export:
    connection: warehouse
    path: exports/features.parquet

transforms:
  export_features:
    type: sync
    inputs: {data: features}
    outputs: {data: features_export}
```

| Port | Kind | Description |
| --- | --- | --- |
| Input `data` | Dataset | Required. The dataset to copy. |
| Output `data` | Dataset | The same rows. |

A `sync` transform has no fields of its own.

## Related pages

- See the [data node reference](data-nodes.md) for what a transform reads and writes.
- See the [op reference](ops.md) for the ops of a `query` transform.
- See [Flows and nodes](../concepts/flows-and-nodes.md) for how data nodes and transforms form a flow.
