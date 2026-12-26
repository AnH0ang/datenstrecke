---
title: "Check your data"
description: "Add checks to a node so that bad data doesn't become the current snapshot. Learn the check types and what happens when one fails."
---

A check is an assertion on the output of a node.
When a node builds, its checks run on the new snapshot before the snapshot becomes current. If a check fails, the environment keeps the last good snapshot, and the nodes that read the output don't see the bad data.

## Add a check in the Studio

1. On the canvas, click the node.
1. In the inspector, click the **Checks** tab.
1. Click **Add check**, and then choose a check, such as **No nulls**.
1. Fill in the fields of the check.
1. Optional: To let a failing check warn instead of block, change **blocks** to **only warns**.
1. [Save your edits](edit-flows.md#save-your-edits).

![The Checks tab of the features node with four checks: a unique key, a no nulls check, a rule, and a row count, followed by their last results](../images/node-checks.png)

The **Last results** section shows how each check did on the current snapshot.

## Add a check in YAML

Checks are a list under the `checks` field of a node. Each check has one key, which names its type:

```yaml title="flows/features.yaml"
features:
  type: query
  input: customers
  ops:
    - join: {with: activity, on: [customer_id], how: left}
  checks:
    - unique: [customer_id]
    - not_null: [customer_id, churned]
    - expr: tenure_days >= 0
    - row_count: {min: 1000}
    - accepted_values: {plan: [free, basic, pro]}
      severity: warn
```

## Check types

| Check in the Studio | Key | Passes when |
| --- | --- | --- |
| **No nulls** | `not_null` | The listed columns have a value in every row. |
| **Unique key** | `unique` | The listed columns identify each row. |
| **Rule** | `expr` | An expression is true for every row. |
| **Accepted values** | `accepted_values` | A column holds only listed values. |
| **Row count** | `row_count` | The number of rows is within bounds. |
| **Freshness** | `freshness` | The newest value of a time column is recent enough. |
| **Schema contract** | `schema` | Columns and types match a pinned contract. |
| **Metric** | `metric` | A model metric meets a bound. Use it on `train` and `evaluate` nodes. |
| **Drift** | `drift` | The distribution of the columns stays close to a reference. |
| **Approval** | `approval` | A person approves the snapshot. See [Approve a snapshot](../operate/approvals.md). |

For the fields of each check, see the [check reference](../reference/checks.md).

## What happens when a check fails

Every check has a severity, which is `error` unless you set it to `warn`.

| Severity | In the Studio | When the check fails |
| --- | --- | --- |
| `error` | **blocks** | The node fails. The pointer stays on the last good snapshot, and the nodes that read the output are skipped. |
| `warn` | **only warns** | The result is recorded and shown. The new snapshot becomes current. |

On the command line, a build prints each failing check under its node and exits with code 1 when a blocking check fails.

A check needs a stored output. If a node has `materialize: false`, move its checks to a node that reads it.

## Change checks without rebuilding

Checks aren't part of the fingerprint of a node, so adding or changing a check doesn't rebuild the node.
The next build runs the new check on the snapshot that already exists. The plan shows the node with the action `reuse` and a reason such as `1 check to run`.

## See the results

The **Checks** page lists every check of the environment with its current result, and failing checks come first.
To follow one check over time, look at its **History** column, and filter by node or by time range.

![The Checks page with the passed checks of the project, the node of each one, and the time of its last run](../images/checks.png)

To find the rows that break a check, open the dataset page of the node, click the **Checks** tab, and then click **Show the rows** next to the failing check. This works for the checks that judge single rows: **No nulls**, **Unique key**, **Rule**, and **Accepted values**.

## Guard a model

Two checks compare a model with what came before, which makes them useful as gates for training:

```yaml title="flows/model.yaml"
evaluation:
  type: evaluate
  model: churn_model
  input: split.test
  checks:
    - metric: {name: roc_auc, min: 0.75}

scores:
  type: predict
  model: churn_model
  input: features_binned
  checks:
    - drift: {against: churn_model, max_psi: 0.2}
```

The `metric` check fails when the model is worse than the bound. The `drift` check compares the rows that the model scores with the data that it was trained on, and fails when the population stability index of a column is greater than the bound.

## Related pages

- See the [check reference](../reference/checks.md) for every field.
- See [Snapshots and builds](../concepts/snapshots.md#pointers) for how pointers keep the last good data.
- See [Send notifications](../operate/notifications.md) to hear about a failed check in `prod`.
