---
title: "Check your data"
description: "Add checks to a dataset so that bad data doesn't become the current snapshot. Learn the check types and what happens when one fails."
---

A check is an assertion on a dataset.
When a transform writes a dataset, the checks of the dataset run on the new snapshot before the snapshot becomes current. If a check fails, the environment keeps the last good snapshot, and the transforms that read the dataset don't see the bad data.

## Add a check in the Studio

1. On the canvas, click the dataset.
1. In the inspector, go to the checks of the dataset.
1. Click **Add check**, and then choose a check, such as **No nulls**.
1. Fill in the fields of the check.
1. Optional: To let a failing check warn instead of block, change **blocks** to **only warns**.
1. [Save your edits](edit-flows.mdx#save-your-edits).

![The checks of the features dataset: a unique key, a no nulls check, a rule, and a row count with a bound that fails and one that warns, followed by their last results](../images/node-checks.png)

The **Last results** section shows how each check did on the current snapshot.

## Start from suggested checks

The Studio can suggest checks from the rows that a dataset has now:

1. In the inspector, go to the checks of the dataset. If it has none yet, the list **Suggested checks** is already there. Otherwise, click **Suggest checks**.
1. Read the reason below each suggestion, such as `No null in 120,000 rows` or `4 distinct values in 120,000 rows`.
1. Click **Add** next to a suggestion, or **Add all**. Then change its fields like the ones of any other check.

![The inspector of the activity dataset with seven suggested checks, each with its reason and a button Add](../images/check-suggestions.png)

The current snapshot passes every suggested check. Whether new data must pass it too is for you to decide: a column without a null can still be allowed to have one.

The suggestions come from the statistics of the current snapshot, so they need a dataset that was built.

If a [language model](assistant.mdx#draft-checks-for-a-dataset) is connected, it can choose among the suggestions and say what each check is for. To let it, click **Draft checks**.

## Add a check in YAML

Checks are a list under the `checks` field of a dataset. Each check has one key, which names its type:

```yaml title="flows/features.yaml"
datasets:
  features:
    checks:
      - unique: [customer_id]
      - not_null: [customer_id, churned]
      - expr: tenure_days >= 0
      - row_count: {min: 1000}
      - statistic: {column: spend, name: mean, min: 10, max: 500}
      - accepted_values: {plan: [free, basic, pro]}
        severity: warn
```

The transform that writes `features` names it in its `outputs`. The entry under `datasets` adds the checks.

## Check types

| Check in the Studio | Key | Passes when |
| --- | --- | --- |
| **No nulls** | `not_null` | The listed columns have a value in every row. |
| **Unique key** | `unique` | The listed columns identify each row. |
| **Rule** | `expr` | An expression is true for every row. |
| **Expected share** | `share` | An expression is true for a share of the rows of a segment, such as 90% of the customers on a plan. |
| **Accepted values** | `accepted_values` | A column holds only listed values. |
| **Exists in another dataset** | `exists_in` | Every value of a column is there in another dataset as well. |
| **Statistic** | `statistic` | The mean, the sum, a quantile, or another statistic of a column is within bounds. |
| **Row count** | `row_count` | The number of rows is within bounds. |
| **As usual** | `usual` | The number of rows or a statistic is about the same as in the last builds. |
| **Freshness** | `freshness` | The newest value of a time column is recent enough. |
| **Schema contract** | `schema` | Columns and types match a pinned contract. |
| **Metric** | `metric` | A model metric meets a bound. Use it on a model or an evaluation. |
| **Drift** | `drift` | The distribution of the columns stays close to a reference. |
| **Approval** | `approval` | A person approves the snapshot. See [Approve a snapshot](../operate/approvals.md). |

For the fields of each check, see the [check reference](../reference/checks.md).

## What happens when a check fails

Every check has a severity, which is `error` unless you set it to `warn`.

| Severity | In the Studio | When the check fails |
| --- | --- | --- |
| `error` | **blocks** | The step that writes the dataset fails. The pointer stays on the last good snapshot, and the transforms that read the dataset are skipped. |
| `warn` | **only warns** | The result is recorded and shown. The new snapshot becomes current. |

A transform with several outputs, such as a `split` transform, publishes them together. If a blocking check fails on one of them, none of them becomes current.

An external dataset that a transform writes is checked before it leaves the store. If a blocking check fails, nothing is written to the connection.

On the command line, a build prints each failing check under its step and exits with code 1 when a blocking check fails.

A check needs a snapshot:

- If a dataset has `stored: false`, move its checks to a dataset that is made from it.
- A dataset that is read from files keeps no snapshot. To check it, set `stored: true` on it.

## Warn before a check fails

A check that compares a number with a bound can have a second bound, `warn`, that is reached first. Beyond `warn` the check only warns, and beyond the other bound it fails:

```yaml
- row_count: {min: 1000, warn: {min: 5000}}
- drift: {against: churn_model, max_psi: 0.2, warn: 0.1}
```

With 3,000 rows, the first check records a warning, and the new snapshot becomes current. With 800 rows, it blocks. The check still has one result, so the pages and the plan show it like any other.

In the Studio, the fields next to the yellow mark hold the bound that warns, and the ones next to the red mark the bound that fails.

The checks `statistic`, `row_count`, `share`, `usual`, `freshness`, `metric`, and `drift` can warn first, and so can a tolerance.

## Allow some rows to break a rule

Real data is rarely perfect. Give the checks `not_null`, `unique`, `accepted_values`, and `exists_in` a `tolerance` next to their key, as a number of rows or as a share of all rows:

```yaml
- not_null: [email]
  tolerance: {share: 0.05, warn: 0.01}
- exists_in: {dataset: stations, columns: {from_station: station_id}}
  tolerance: {rows: 10}
```

The first check fails when more than 5% of the rows have no email, and warns when it's more than 1%. The result always says how many rows it found, also when the check passes, and **Show the rows** lists them.

## Compare a build with the ones before it

You often don't know the right bound, but you know that today should look like yesterday. The `usual` check learns its bounds from the last builds:

```yaml
- usual: {name: rows}
  severity: warn
- usual: {name: mean, column: spend}
  severity: warn
```

It takes the median of the last 30 builds, and the median of how far they lie from it, which is their usual distance. A value may be up to 6 of these distances away from the median. A few odd builds change neither number much, and the result says what was expected: `6,200 rows, the median of the last 20 builds is 4,002, expected at most 4,617`. With a second bound for a warning, what is expected is the range without a warning.

What to know before you use it:

- **It needs 8 builds.** Until then it passes, and its result says how many builds there are. They count from before you add the check, and each environment has builds of its own.
- **Only builds that became current count.** Data that a blocking check keeps out every day doesn't become usual by coming back every day.
- **A change that is meant to stay needs your word.** A check that blocks keeps stopping it. With `severity: warn`, the new snapshots become current, and the new level is the usual one once half of the last builds have it.
- **It doesn't know the days of the week.** If a dataset has far fewer rows on weekends, the weekends look unusual. Use `row_count` with fixed bounds there.

## Check that values exist in another dataset

The `exists_in` check finds rows that point at nothing, such as trips from a station that the table of the stations doesn't have:

```yaml title="flows/trips.yaml"
datasets:
  trips:
    checks:
      - exists_in: {dataset: stations, columns: {from_station: station_id}}
```

A build brings `stations` up to date before it checks `trips`, even though no transform reads it for `trips`. That's also true for a build of `trips` alone. If `stations` changes later, the next build runs the check again.

## Change checks without rebuilding

Checks aren't part of a fingerprint, so adding or changing a check doesn't run the transform again.
The next build runs the new check on the snapshot that already exists. The plan shows the step with the action `reuse` and a reason such as `1 check to run`.

## See the results

The **Checks** page lists every check of the environment with its current result, and failing checks come first.
To follow one check over time, look at its **History** column, and filter by dataset or by time range.

![The Checks page with the passed checks of the project, the dataset of each one, and the time of its last run](../images/checks.png)

Below the list, every check with a number has a chart of its value. The green range is what was expected at each time, a dashed red line is a bound that blocks, and a yellow or red mark is a build that warned or failed. Point at the line to read the result. A bound that is far away from the values has no line.

To find the rows that break a check, open the page of the dataset, click the **Checks** tab, and then click **Show the rows** next to the check. The **Data** tab then says how many rows break which check, and **Show all rows** brings back the others. This works for the checks that judge single rows: **No nulls**, **Unique key**, **Rule**, **Expected share**, **Accepted values**, **Exists in another dataset**, and a **Statistic** with a bound for the smallest or the largest value.

## Guard a model

Two checks compare a model with what came before, which makes them useful as gates for training:

```yaml title="flows/model.yaml"
datasets:
  evaluation:
    checks:
      - metric: {name: roc_auc, min: 0.75}

  churn_scores:
    connection: warehouse
    path: ml/churn_scores.parquet
    checks:
      - drift: {against: churn_model, max_psi: 0.2}
```

The `metric` check fails when the model is worse than the bound. The `drift` check compares the rows that the model scores with the data that it was trained on, and fails when the population stability index of a column is greater than the bound. See [Watch a model in use](../models/monitor.md) for other measures and for the page that shows every column.

## Related pages

- See the [check reference](../reference/checks.md) for every field.
- See [Snapshots and builds](../concepts/snapshots.md#pointers) for how pointers keep the last good data.
- See [Send notifications](../operate/notifications.md) to hear about a check that fails or warns in `prod`.
