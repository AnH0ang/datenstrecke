---
title: "Checks"
description: "Every check type with its fields: not_null, unique, expr, share, accepted_values, exists_in, statistic, row_count, usual, freshness, schema, metric, drift, and approval."
---

A check is an entry in the `checks` list of a dataset.
It's a mapping with one key that names the check, an optional `severity`, and for some checks a `tolerance`.

```yaml
datasets:
  features:
    checks:
      - not_null: [customer_id]
        tolerance: {rows: 5}
      - row_count: {min: 1000}
        severity: warn
```

| Field | Default | Description |
| --- | --- | --- |
| `severity` | `error` | `error` blocks: a failing check fails the step that writes the dataset, and the new snapshot doesn't become current. `warn` records the result and lets the snapshot through. |
| `tolerance` | None | How many rows may break the rule. For `not_null`, `unique`, `accepted_values`, and `exists_in`. See [Tolerance](#tolerance). |

Checks run on a snapshot, so a dataset with checks must keep one. See [Snapshots](datasets.md#snapshots).

See [Check your data](../build/checks.md) for how checks behave during a build.

## Two bounds

A check that compares a number with a bound has a field `warn` for a second, closer bound. Beyond `warn`, the result is a warning, and the snapshot becomes current. Beyond the other bound, the check fails.

```yaml
- row_count: {min: 1000, max: 100000, warn: {min: 5000}}
- freshness: {column: ts, max_age: 7d, warn: 2d}
```

Where a check has `min` and `max`, `warn` has them too, and you can give one of them. Otherwise it's a single value. `warn` has to lie inside of the other bounds. With `severity: warn`, the check never blocks, and one bound is enough.

## Tolerance

```yaml
- not_null: [email]
  tolerance: {share: 0.05, warn: 0.01}
```

| Field | Description |
| --- | --- |
| `rows` | The largest number of rows that may break the rule. |
| `share` | The largest share of all rows that may break it, from 0 to 1. |
| `warn` | A smaller number or share, from which the check [only warns](#two-bounds). |

Give either `rows` or `share`. A row counts once, also when several of the listed columns break the rule.

## not_null

Passes when the listed columns have no null.

```yaml
- not_null: [customer_id, churned]
```

## unique

Passes when the listed columns, taken together, identify each row. For a [tolerance](#tolerance), every row counts that repeats an earlier one.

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
| `warn` | Closer bounds, from which the check [only warns](#two-bounds). |

Give `min`, `max`, or both. If no row is in the segment, the check fails, because nothing was tested.

## accepted_values

Passes when each listed column holds only the listed values. Nulls pass. Add a `not_null` check to forbid them.

```yaml
- accepted_values:
    plan: [free, basic, pro]
    country: [DE, AT, CH]
```

## exists_in

Passes when the values of a column, or of several columns taken together, exist in another dataset. It's what a foreign key promises in a database.

```yaml
- exists_in: {dataset: stations, columns: {from_station: station_id}}
```

| Field | Description |
| --- | --- |
| `dataset` | Required. The dataset that has the values. It must be a table that keeps a snapshot, and it can't be made from the dataset with the check. |
| `columns` | Required. Each column to the column of the other dataset that holds its values. Both need the same type. |

A row with a null in one of the columns passes. Add a `not_null` check to forbid them.

A build brings the other dataset up to date before it runs the check, also when you build only the dataset with the check. If the other one fails, the step with the check is skipped. If the other dataset has no snapshot, because its transform is disabled and was never built, the check fails: nobody can say whether the values are there.

## statistic

Passes when a statistic of a column is within bounds.

```yaml
- statistic: {column: spend, name: mean, min: 10, max: 500, warn: {max: 300}}
- statistic: {column: minutes, name: quantile, quantile: 0.95, max: 120}
```

| Field | Description |
| --- | --- |
| `column` | Required. A column of numbers, or for `distinct` any column. |
| `name` | Required. `min`, `max`, `mean`, `median`, `sum`, `std`, `quantile`, or `distinct`, the number of distinct values. |
| `quantile` | For `quantile`: the share of the values below it, such as `0.95`. |
| `min` | The smallest allowed value of the statistic. |
| `max` | The largest allowed value of the statistic. |
| `warn` | Closer bounds, from which the check [only warns](#two-bounds). |

Give `min`, `max`, or both. Nulls and values that are no number don't count. If a column has too few values for the statistic, the check fails.

## row_count

Passes when the number of rows is within bounds. Give `min`, `max`, or both.

```yaml
- row_count: {min: 1000, max: 10000000}
```

`warn` holds closer bounds, from which the check [only warns](#two-bounds).

## usual

Passes when the number of rows or a statistic is about the same as in the last builds of the dataset in the same environment.

```yaml
- usual: {name: rows}
  severity: warn
- usual: {name: median, column: spend, spread: 10, warn: 5}
```

| Field | Default | Description |
| --- | --- | --- |
| `name` | | Required. `rows`, `min`, `max`, `mean`, `median`, `sum`, `std`, or `distinct`. |
| `column` | | The column, for every name but `rows`. |
| `builds` | `30` | From how many of the last builds the check learns, from 8 to 100. |
| `spread` | `6` | How far from the median a value may lie, as a multiple of the usual distance. |
| `warn` | | A smaller multiple, from which the check [only warns](#two-bounds). |
| `min_change` | `0.01` | A change that is always allowed, as a share of the median. It matters for a dataset that hardly ever changes. |

The usual distance is the median of how far the last builds lie from their median. With builds of 98, 100, 101, 100, 99, 100, 102, and 100 rows, the median is 100 and the usual distance is 0.5, so a new build may have 97 to 103 rows.

The check passes as long as there are fewer than 8 builds. Only builds that became current count, and only the ones before the snapshot, so a snapshot is judged once and keeps its result. The store remembers the numbers of the last 100 builds per dataset and environment, also after their snapshots are [deleted](../concepts/snapshots.md#retention).

## freshness

Passes when the newest value of a time column is recent enough.

```yaml
- freshness: {column: ts, max_age: 2d}
```

| Field | Description |
| --- | --- |
| `column` | Required. A date or datetime column. |
| `max_age` | Required. A duration, such as `12h` or `2d`. |
| `warn` | A shorter duration, from which the check [only warns](#two-bounds). |

The age is measured against the date of the run, not against the clock: the newest value can be at most `max_age` older than the start of that date. A check on the same snapshot can therefore fail on a later run date.

The check runs in a build. To hear about it when no build runs, give the dataset a [`max_age`](datasets.md#highest-age).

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

On a dataset that is read from a [web service](datasets.md#web-services), the contract also names the columns of an answer without rows.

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
| `warn` | Closer bounds, `min`, `max`, or `min_delta`, from which the check [only warns](#two-bounds). |

Give at least one of `min`, `max`, or `min_delta`. If the dataset has no metric of that name, the check fails and lists the metrics that exist.

On a model, the check judges the metrics that were measured during training. On an evaluation, it judges the metrics of the `evaluate` transform.

## drift

Passes when the distribution of the columns stays close to a reference.

```yaml
- drift: {against: churn_model, max_psi: 0.2, columns: [spend, n_events]}
- drift:
    against: churn_model
    measure: jensen_shannon
    max: 0.15
    bounds:
      plan: {max: 0.05}
      spend: {measure: kolmogorov_smirnov, max: 0.4, warn: 0.3}
```

| Field | Default | Description |
| --- | --- | --- |
| `against` | | Required. The name of a dataset, or `previous`. A model compares with its training data, a table with its current snapshot, and `previous` with the snapshot before. |
| `measure` | `psi` | How the distance is measured: `psi`, `jensen_shannon`, `kolmogorov_smirnov`, or `total_variation`. See [Choose a measure](../models/monitor.md#choose-a-measure). |
| `max` | `0.2` for `psi`, `0.1` for the others | The largest allowed value of the measure. |
| `max_psi` | `0.2` | The same as `max`, for the measure `psi`. Give one of them. |
| `warn` | | A smaller value, from which the check [only warns](#two-bounds). |
| `columns` | Every shared column with numbers, texts, or booleans | The columns to compare. |
| `bounds` | | Columns with settings of their own: a mapping from a column to its `max`, its `warn`, and its `measure`. |

The check measures each column and keeps every result. It fails when one column is beyond its bound, and the result names the column that went the furthest beyond.

- **Numbers and times** are compared over ten buckets with equal shares of the reference. `kolmogorov_smirnov` needs no buckets.
- **Other columns** are compared by value. They have no order, so they get `total_variation` in the place of `kolmogorov_smirnov`.
- **Nulls** and values that the reference doesn't have form buckets of their own.
- **Times and free text** are left out unless `columns` or `bounds` name them. A text counts as free when more than half of the rows of the reference have a value of their own there, from 100 rows on. Of a free text, the length is compared.

A column in `bounds` takes what it leaves out from the check, as long as it has the same measure. With another measure, the default of this measure counts.

If there's no reference yet, such as on the first build, the check passes.

The reference needs a snapshot. A model that learns directly from a file, and a dataset with `stored: false`, have none, so there will never be anything to compare with. The static check points this out, and in a build the drift check then warns, whatever its severity. Set `stored: true` on the dataset that the message names, and train the model again.

## approval

Holds the new snapshot until a person approves it. The value is the environment in which a person decides.

```yaml
- approval: prod
```

In every other environment, the check passes without a question. See [Approve a snapshot](../operate/approvals.md).
