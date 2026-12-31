---
title: "Watch a model in use"
description: "See which columns have drifted away from the training data, join the truth once it is known, and follow the metrics of a model over time."
---

A model learns from the past. Once it's in use, two things can go wrong: the rows that it scores stop looking like the ones that it learned from, or they still look the same but turn out differently.
The first is visible at once, and the **Drift** tab of the model page shows it. The second takes the truth, which often comes weeks later, and the **Quality** tab shows it.

## See what has drifted

1. Click **Models** in the sidebar, and then click the name of a model.
1. Click the **Drift** tab.

The tab compares the newest build of a dataset that the model scored with the rows that this version of the model learned from. When the model scores several datasets, choose one at the top right, and beside it an older build.

The sentence at the top says whether anything has drifted, and which columns. Below it are four parts:

| Part | What it shows |
| --- | --- |
| The list of columns | How far each column has moved, the worst one first. The line in the middle of each bar is the bound. **Importance** is the share of a feature in what the model depends on. |
| The selected column | The values in the training data and in the scored rows beside each other, and what each of the last builds measured. |
| **Predictions** | What the model says about the scored rows, and what it said about the rows of its newest evaluation. Below that, the average prediction of each build. |
| **Drift and importance** | Both numbers of each feature in one plot. |

![The Drift tab of churn_model: two of ten columns have drifted. Beside them are the values of days_since_seen in the training data and in the scored rows, and its drift over five builds, and below them the predictions and the plot of drift and importance](../images/model-drift.png)

Start with **Drift and importance**. A column at the top right has moved, and the model depends on it. A column at the top left has moved as well, but the model hardly uses it.
When the predictions have changed although no column has drifted much, look for several columns that have moved a little.

The tab also works without a check. It then uses the usual bounds, and has nothing to show for the builds before.

### Check for drift in every build

A `drift` check measures every build, keeps the result of each column, and can warn you:

```yaml title="flows/model.yaml"
datasets:
  churn_scores:
    connection: warehouse
    path: ml/churn_scores.parquet
    checks:
      - drift: {against: churn_model, max_psi: 0.2, warn: 0.1}
        severity: warn
```

With `severity: warn`, the scores are still published, and a [notification](../operate/notifications.md) for the event `check_warned` can tell you to retrain.

The check reads the rows that the model learned from again, so the dataset of these rows has to keep a [snapshot](../reference/datasets.md#snapshots). For a model that learns directly from a file, set `stored: true` on the dataset of the file. Until then, the check can't judge anything, and warns about that.

Without `columns`, the check compares every column that both sides have, except times and free text: a date moves on with every build, and every new text is another one. Name such a column to compare it anyway. Of a free text, only the length is compared.

Columns differ in how much they may move. `bounds` gives a column a bound of its own, and if you want, another measure:

```yaml
checks:
  - drift:
      against: churn_model
      measure: jensen_shannon
      max: 0.15
      bounds:
        plan: {max: 0.05}
        days_since_seen: {measure: kolmogorov_smirnov, max: 0.4, warn: 0.3}
    severity: warn
```

### Choose a measure

| Measure | What it is | Fits |
| --- | --- | --- |
| `psi` | The population stability index. It has no upper end. Many people read 0.1 as a small change and 0.2 as a large one. | Every column. It's the default. |
| `jensen_shannon` | 0 when both sides are the same, and 1 when they have nothing in common. Values that are new don't blow it up, as they do with the index. | Every column, above all categories with rare values. |
| `kolmogorov_smirnov` | The largest difference between the shares of the rows below any value. 0.3 means that there is a value with 30 percentage points more rows below it on one side. | Numbers and times. Other columns get the total variation instead, because they have no order. |
| `total_variation` | The share of the rows that would have to change their value to make both sides the same. | Categories. |

None of them depends on the number of rows, so the same bound works for a small and for a large build. That's why there is no statistical test such as chi-square: with many rows, a test finds a difference in every column, however small it is.

## Follow the quality over time

The **Quality** tab draws the metrics of every `evaluate` transform that reads the model, one point for each build. A vertical line marks the build in which another version took over. The dashed lines are the bounds of the [`metric` checks](evaluate-and-score.md#gate-a-model-with-a-metric), and the green area is what they expect.
The sentence above the chart compares the newest value with the first one that the same version had.

![The Quality tab of demand_model: the mean absolute error of forecast_quality over six builds, below the bound, and a table with the metrics of each build](../images/model-quality.png)

An evaluation on rows that you held out before the training says little about the use of a model, because these rows don't change. To see whether the model gets worse, evaluate what it said about real rows, once you know the truth.

### Join the truth that comes later

You need three things: the predictions as they were made, the truth, and a key that both have.

1. Keep the predictions. Write each build to a file of its own, with the date of the run in its path:

    ```yaml title="flows/demand.yaml"
    datasets:
      demand_forecast:
        connection: warehouse
        path: forecast/${run.date}.parquet
    ```

1. Read all of these files as one dataset, and join the truth by the key. Rows whose truth isn't known yet find no match and are left out:

    ```yaml title="flows/demand.yaml"
    datasets:
      forecasts_made:
        connection: warehouse
        path: forecast/*.parquet

    transforms:
      match_outcomes:
        type: join
        inputs: {data: forecasts_made, other: station_days}
        outputs: {data: forecasts_judged}
        on: [station_id, day]
    ```

1. Evaluate the result with `recorded: true`:

    ```yaml title="flows/demand.yaml"
    datasets:
      forecast_quality:
        checks:
          - metric: {name: mae, max: 5, warn: {max: 3.5}}
            severity: warn

    transforms:
      evaluate_forecasts:
        type: evaluate
        inputs: {model: demand_model, data: forecasts_judged}
        outputs: {evaluation: forecast_quality}
        recorded: true
        groups: [made_on]
    ```

1. Build `forecast_quality` whenever new truth arrives, for example with a [trigger](../operate/triggers.md).

`recorded: true` measures the predictions that stand in the rows already. Without it, the transform asks the current version of the model again, and that version may have learned from these very rows.
The rows need the column that the model predicts, and the columns that a [`predict` transform](evaluate-and-score.md#score-rows) adds: `prediction`, and for a classifier the probabilities. The features are optional. Without them, the evaluation has no explanations.

`groups` is useful here. With the date of the prediction as a group, one evaluation shows how good the predictions of each date were. Take a column with up to 20 dates, such as the week.

The [bike share example](../examples.md) has all of this in its flow `demand`.

:::note

A dataset with `${run.date}` in its path names one file, so the pattern `forecast/*.parquet` belongs into a second dataset. The flow doesn't know that both lead to the same files. To judge the newest forecast in the same build, start two builds, one after the other.

:::

## What is kept

The results of the last 100 builds of each dataset are stored for every environment, also after [retention](../concepts/snapshots.md) has deleted the rows: the drift of every column, the metrics, their bounds, and the versions of the models. The history of a branch starts with its first build.

To compare the values of a column, the rows have to be there. datenstrecke keeps the training data of every version that an environment uses.

## Related pages

- See [Evaluate and score](evaluate-and-score.md) for the transforms that measure a model and use it.
- See [Manage model versions](versions.md) to compare a new version with the current one on the same rows.
- See the [check reference](../reference/checks.md#drift) for every field of the `drift` check.
- See [Send notifications](../operate/notifications.md) to hear of a check that warns.
