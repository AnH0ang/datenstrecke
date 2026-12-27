A check is an assertion on a dataset. When a transform writes a dataset, the checks of the dataset run on the new snapshot before the snapshot becomes current. If a check fails, the environment keeps the last good snapshot, and the transforms that read the dataset don't see the bad data.

## Add a check in the Studio

1. On the canvas, click the dataset.
2. In the inspector, go to the checks of the dataset.
3. Click **Add check**, and then choose a check, such as **No nulls**.
4. Fill in the fields of the check.
5. Optional: To let a failing check warn instead of block, change **blocks** to **only warns**.
6. [Save your edits](<https://anh0ang.github.io/datenstrecke/v0.1.0/build/edit-flows/index.md#save-your-edits>).

[![The checks of the features dataset: a unique key, a no nulls check, a rule, and a row count, followed by their last results](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/node-checks.png>)](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/node-checks.png>)

The **Last results** section shows how each check did on the current snapshot.

## Add a check in YAML

Checks are a list under the `checks` field of a dataset. Each check has one key, which names its type:

flows/features.yaml

```yaml
datasets:
  features:
    checks:
      - unique: [customer_id]
      - not_null: [customer_id, churned]
      - expr: tenure_days >= 0
      - row_count: {min: 1000}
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
| **Accepted values** | `accepted_values` | A column holds only listed values. |
| **Row count** | `row_count` | The number of rows is within bounds. |
| **Freshness** | `freshness` | The newest value of a time column is recent enough. |
| **Schema contract** | `schema` | Columns and types match a pinned contract. |
| **Metric** | `metric` | A model metric meets a bound. Use it on a model or an evaluation. |
| **Drift** | `drift` | The distribution of the columns stays close to a reference. |
| **Approval** | `approval` | A person approves the snapshot. See [Approve a snapshot](<https://anh0ang.github.io/datenstrecke/v0.1.0/operate/approvals/index.md>). |

For the fields of each check, see the [check reference](<https://anh0ang.github.io/datenstrecke/v0.1.0/reference/checks/index.md>).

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

## Change checks without rebuilding

Checks aren't part of a fingerprint, so adding or changing a check doesn't run the transform again. The next build runs the new check on the snapshot that already exists. The plan shows the step with the action `reuse` and a reason such as `1 check to run`.

## See the results

The **Checks** page lists every check of the environment with its current result, and failing checks come first. To follow one check over time, look at its **History** column, and filter by dataset or by time range.

[![The Checks page with the passed checks of the project, the dataset of each one, and the time of its last run](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/checks.png>)](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/checks.png>)

To find the rows that break a check, open the page of the dataset, click the **Checks** tab, and then click **Show the rows** next to the failing check. This works for the checks that judge single rows: **No nulls**, **Unique key**, **Rule**, and **Accepted values**.

## Guard a model

Two checks compare a model with what came before, which makes them useful as gates for training:

flows/model.yaml

```yaml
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

The `metric` check fails when the model is worse than the bound. The `drift` check compares the rows that the model scores with the data that it was trained on, and fails when the population stability index of a column is greater than the bound.

## Related pages

- See the [check reference](<https://anh0ang.github.io/datenstrecke/v0.1.0/reference/checks/index.md>) for every field.
- See [Snapshots and builds](<https://anh0ang.github.io/datenstrecke/v0.1.0/concepts/snapshots/index.md#pointers>) for how pointers keep the last good data.
- See [Send notifications](<https://anh0ang.github.io/datenstrecke/v0.1.0/operate/notifications/index.md>) to hear about a failed check in `prod`.
