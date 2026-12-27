---
title: "Checks"
description: "Every check type with its fields: not_null, unique, expr, share, accepted_values, row_count, freshness, schema, metric, drift, and approval."
---

A check is an entry in the `checks` list of a dataset.
It's a mapping with one key that names the check, and an optional `severity`.

```yaml
datasets:
  features:
    checks:
      - not_null: [customer_id]
      - row_count: {min: 1000}
        severity: warn
```

| Field | Default | Description |
| --- | --- | --- |
| `severity` | `error` | `error` blocks: a failing check fails the step that writes the dataset, and the new snapshot doesn't become current. `warn` records the result and lets the snapshot through. |

Checks run on a snapshot, so a dataset with checks must keep one. See [Snapshots](datasets.md#snapshots).

See [Check your data](../build/checks.md) for how checks behave during a build.

## not_null

Passes when the listed columns have no null.

```yaml
- not_null: [customer_id, churned]
```

## unique

Passes when the listed columns, taken together, identify each row.

```yaml
- unique: [customer_id, month]
```

## expr

Passes when an [expression](expressions.md) is true for every row. A row for which the expression is null counts as a failure.

```yaml
- expr: tenure_days >= 0 AND spend >= 0
```

## share

Passes when an [expression](expressions.md) is true for a share of the rows of a segment.

```yaml
- share: {where: plan = 'free', expr: prediction, min: 0.9}
```

| Field | Description |
| --- | --- |
| `expr` | Required. What is expected of a row. A row for which it's null isn't as expected. |
| `where` | The rows of the segment. Without it, every row counts. |
| `min` | The smallest allowed share, from 0 to 1. |
| `max` | The largest allowed share. |

Give `min`, `max`, or both. If no row is in the segment, the check fails, because nothing was tested.

Passes when each listed column holds only the listed values. Nulls pass. Add a `not_null` check to forbid them.

```yaml
- accepted_values:
    plan: [free, basic, pro]
    country: [DE, AT, CH]
```

## row_count

Passes when the number of rows is within bounds. Give `min`, `max`, or both.

```yaml
- row_count: {min: 1000, max: 10000000}
```

## freshness

Passes when the newest value of a time column is recent enough.

```yaml
- freshness: {column: ts, max_age: 2d}
```

| Field | Description |
| --- | --- |
| `column` | Required. A date or datetime column. |
| `max_age` | Required. A duration, such as `12h` or `2d`. |

The age is measured against the date of the run, not against the clock: the newest value can be at most `max_age` older than the start of that date. A check on the same snapshot can therefore fail on a later run date.

## schema

Passes when the listed columns exist with the listed types. Columns that the contract doesn't list are allowed.

```yaml
- schema:
    customer_id: Int64
    plan: String
    signup_date: Date
```

Write a type the way Polars prints it, such as `Int64`, `List(String)`, or `Datetime(time_unit='us', time_zone='UTC')`.
In the Studio, **Pin the current schema** fills the contract from the columns that the dataset has now.

## metric

Passes when a metric of a model meets a bound. It belongs to a model or to an evaluation.

```yaml
- metric: {name: roc_auc, min: 0.75}
```

| Field | Description |
| --- | --- |
| `name` | Required. The metric, such as `roc_auc` or `rmse`, or the name of a [function of the project](../models/train.md#use-a-metric-of-your-own) that measures the model. An evaluation can also have `profit` and `parity_COLUMN`. |
| `min` | The smallest allowed value. |
| `max` | The largest allowed value. |
| `min_delta` | The smallest allowed change against the current snapshot of the dataset. With `0`, a new version must be at least as good. |

Give at least one of `min`, `max`, or `min_delta`. If the dataset has no metric of that name, the check fails and lists the metrics that exist.

On a model, the check judges the metrics that were measured during training. On an evaluation, it judges the metrics of the `evaluate` transform.

## drift

Passes when the distribution of the columns stays close to a reference.

```yaml
- drift: {against: churn_model, max_psi: 0.2, columns: [spend, n_events]}
```

| Field | Default | Description |
| --- | --- | --- |
| `against` | | Required. The name of a dataset, or `previous`. A model compares with its training data, a table with its current snapshot, and `previous` with the snapshot before. |
| `max_psi` | `0.2` | The largest allowed population stability index. |
| `columns` | Every shared column | The columns to compare. |

The check computes the population stability index for each column and judges the largest one. Numeric columns are compared over ten buckets with equal shares of the reference. Other columns are compared by value. Nulls and values that the reference doesn't have form buckets of their own.

If there's no reference yet, such as on the first build, the check passes.

## approval

Holds the new snapshot until a person approves it. The value is the environment in which a person decides.

```yaml
- approval: prod
```

In every other environment, the check passes without a question. See [Approve a snapshot](../operate/approvals.md).
