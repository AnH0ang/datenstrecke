---
title: "Evaluate and score"
description: "Measure a model on labeled rows with an evaluate transform, choose a threshold, score new rows with reasons and rules, and score a file by hand."
---

A trained model is a dataset, and two transform types read it.
An `evaluate` transform measures the model on rows with a known label. A `predict` transform scores rows and gives a dataset with the predictions.
Both take the model on their input `model` and read its current version, so they follow when you train or promote a version.

## Evaluate a model

```yaml title="flows/model.yaml"
datasets:
  evaluation:
    checks:
      - metric: {name: roc_auc, min: 0.75}

transforms:
  evaluate_churn:
    type: evaluate
    inputs: {model: churn_model, data: churn_test}
    outputs: {evaluation: evaluation}
```

| Port | Description |
| --- | --- |
| Input `model` | The model to measure. |
| Input `data` | Rows with the true label, in the column that the model predicts. |
| Output `evaluation` | The dataset that holds the result. |

The evaluation holds one row per metric. It also records what the **Evaluation** tab of the model page shows:

| Model | Plots |
| --- | --- |
| A classifier with two classes | ROC curve, precision and recall, cumulative gain, lift, calibration, and the spread of the probabilities |
| A classifier with more classes | The same curves for each class against all others, except the spread |
| Any classifier with up to 20 classes | The confusion matrix |
| Any classifier with up to 50 classes | The precision, recall, and F1 score of each class |
| A regressor | Actual and predicted values, residuals, and the spread of the residuals |

![The Evaluation tab of a model page with the threshold slider, the metrics at this threshold, the confusion matrix, and the profit](../images/model-evaluation.png)

Below the plots, **Where the model is wrong** divides the rows into parts and shows the share of wrong predictions in each. A dark part is one where the model needs better features or more rows.

Evaluate on rows that the model didn't learn from. In the churn example, the `split_customers` transform keeps 20% of the customers out of the training data for this purpose, in the dataset `churn_test`.

The evaluation computes the [usual metrics](train.md#metrics) for the task of the model. To measure with [functions of your own](train.md#use-a-metric-of-your-own) as well, name them in `metrics`:

```yaml
evaluate_churn:
  type: evaluate
  inputs: {model: churn_model, data: churn_test}
  outputs: {evaluation: evaluation}
  metrics: [steps.metrics:saved, steps.metrics:missed]
```

If the model was trained with a metric of your own, name the function here too. Otherwise the model page has nothing to compare it with.

### See the rows behind a number

Click a cell of the confusion matrix to see its rows, those with the largest error first. Each row shows what the model said, how sure it was, and what moved its prediction the most.
To see the worst predictions of the whole evaluation, click **Show the largest errors**. From a row, **What if it were different?** opens it in the [what-if form](explain.md#try-a-row).

You need the `dataset:preview` scope to see rows. They come from the snapshot that was evaluated, so they are gone once [retention](../concepts/snapshots.md) has deleted it.

## Choose a threshold

A classifier with two classes gives a probability. The threshold is the probability from which on it predicts the second class. It's 0.5 unless you say otherwise.

1. On the **Evaluation** tab, move the slider under **Threshold**. The metrics, the confusion matrix, and the scores of each class follow.
1. To jump to a good place, click **Best f1**, **Best accuracy**, or **Highest profit**.
1. On a branch, click **Use in the flow**. This sets the threshold in every `predict` and `evaluate` transform that reads the model, as unsaved changes.
1. Save the flow.

In a file, set the field `threshold` of both transforms. To change it in one place, use a [parameter](../build/parameters.md):

```yaml
evaluate_churn:
  type: evaluate
  inputs: {model: churn_model, data: churn_test}
  outputs: {evaluation: evaluation}
  threshold: ${params.churn_threshold}

score_customers:
  type: predict
  inputs: {model: churn_model, data: features_binned}
  outputs: {data: churn_scores}
  threshold: ${params.churn_threshold}
```

### Say what errors cost

The best threshold depends on what the errors cost. Under **Profit**, enter what one prediction of each kind brings in. A cost is a negative number. The plot then shows the profit at every threshold.

To keep the values, set `profit` on the `evaluate` transform:

```yaml
evaluate_churn:
  type: evaluate
  inputs: {model: churn_model, data: churn_test}
  outputs: {evaluation: evaluation}
  profit:
    true_positive: 90    # a customer who is called and stays
    false_positive: -10  # a call that wasn't needed
```

The evaluation then has the metric `profit`, the average per row, which a `metric` check can judge.

## Compare groups of rows

A model that is good on average can fail a part of the rows. `groups` names columns whose values get metrics of their own:

```yaml
evaluate_churn:
  type: evaluate
  inputs: {model: churn_model, data: churn_test}
  outputs: {evaluation: evaluation}
  groups: [country, plan]
```

Each group gets the usual metrics, and functions of your own measure all rows only. The columns don't have to be features. Numbers with many values are cut into quarters. Of a text with more than 20 values, the smaller groups are counted together.

### Check that groups are treated alike

A fairness report compares how often each group is predicted to get an outcome:

```yaml
evaluate_loans:
  type: evaluate
  inputs: {model: loan_model, data: loan_test}
  outputs: {evaluation: loan_evaluation}
  fairness: {columns: [gender], outcome: granted}
```

`outcome` is the class that is good to get. Without it, it's the second of two classes.

| Measure | Equal when |
| --- | --- |
| Demographic parity | Each group gets the outcome as often. |
| Equal opportunity | Of the rows that should get the outcome, the same share does in each group. |
| Equalized odds | Equal opportunity holds, and of the rows that shouldn't get it, the same share does. |
| Predictive parity | Of the rows that get the outcome, the same share should. |

Each measure divides the lowest rate of a group by the highest, so 1 is equal treatment. The Studio marks a value under 0.8. Groups with fewer than 20 rows are shown but not compared, and rates that are all below 2% count as equal.

The demographic parity is also a metric with the name `parity_COLUMN`, so a check can hold a model back:

```yaml
datasets:
  loan_evaluation:
    checks:
      - metric: {name: parity_gender, min: 0.8}
```

:::note

The measures contradict each other when groups really differ. Decide which one counts for your use before you look at the numbers. The report can't tell you whether a model is fair.

:::

## Read the warnings

After a training and after an evaluation, datenstrecke looks for signs that the metrics can't be trusted. The model page shows them, and so does the log of the step. A warning doesn't stop a build.

| Warning | What it saw |
| --- | --- |
| Few rows | Fewer than 100 rows measure the model. |
| A rare class | A class has fewer than 5% of the rows, so the accuracy says little. |
| Too good to be true | The main metric is almost perfect, or nearly everything depends on one feature. A column may follow from the outcome. |
| No better than a guess | The model does no better than chance, the average, or the most frequent class. |
| Learned by heart | After a training: the main metric is much better on the rows that the model learned from. |
| Texts that are not used | After a training: no value of a string column is in 1% of the rows, so the model learns nothing from it. [Read it as a text](features.md#read-a-text), or leave it out. |
| Features without use | After a training: a feature has one value only, is mostly empty, or looks like a key. |
| Measured on rows it knows | After an evaluation: rows of the training data are in the evaluated dataset. |
| Worse than when it was validated | After an evaluation: the main metric is much lower than during the training. |

## Gate a model with a metric

A `metric` check on the evaluation turns a number into a gate.
If the model is worse than the bound, the `evaluate` transform fails, and the transforms that read the evaluation are skipped.

```yaml
datasets:
  evaluation:
    checks:
      - metric: {name: roc_auc, min: 0.75}
      - metric: {name: roc_auc, min_delta: 0}
```

`min` and `max` compare the metric with a fixed bound. `min_delta` compares it with the current snapshot: with `min_delta: 0`, a new evaluation must be at least as good as the one that it replaces.

A `metric` check also works on the model itself, where it judges the metrics that were measured during training.

## Score rows

```yaml title="flows/model.yaml"
datasets:
  churn_scores:
    connection: warehouse
    path: ml/churn_scores.parquet

transforms:
  score_customers:
    type: predict
    inputs: {model: churn_model, data: features_binned}
    outputs: {data: churn_scores}
```

A `predict` transform keeps the columns of its input `data` and adds the following columns:

| Model | Added columns |
| --- | --- |
| A regressor | `prediction`, and with an [`interval`](train.md#add-a-range-to-each-prediction) also `prediction_low` and `prediction_high` |
| A classifier with two classes | `prediction` and `probability`, the probability of the second class |
| A classifier with more classes | `prediction` and one `probability_CLASS` column per class |
| A model for [clusters](clusters.md) | `prediction`, the name of the cluster, and with a mixture also `probability` |
| A model for [anomalies](anomalies.md) | `prediction`, whether the row is one, and `score` |

A model that [forecasts](forecast.md) says nothing about single rows. It takes a `forecast` transform instead.

The input `data` must hold every feature column of the model. Extra columns, such as an identifier, pass through.

Because `churn_scores` has a [connection](../manage/connections.md), the scores are written there, where other systems read them.
They are first stored as a snapshot and checked. Only when no blocking check fails does the file in the connection change.

### Add the reasons of each prediction

Whoever acts on a score wants to know where it comes from. `reasons` adds a column with the features that moved the prediction of the row the most:

```yaml
score_customers:
  type: predict
  inputs: {model: churn_model, data: features_binned}
  outputs: {data: churn_scores}
  reasons: 3
```

The column `reasons` is a list, the strongest reason first. Each entry has the following fields:

| Field | Description |
| --- | --- |
| `feature` | The feature column. |
| `value` | Its value in the row, as text. |
| `effect` | What it adds to the probability, or to the predicted value. For a classifier with more than two classes, to the probability of the predicted class. |

See [How effects are computed](explain.md#how-effects-are-computed). Each row takes 16 predictions per feature, so scoring takes longer.
CSV files and most databases can't hold a list. For those, unpack the column in a `python` transform first.

### Override predictions with rules

Some decisions aren't the model's to make. `overrides` lists rules that count more than the model:

```yaml
score_customers:
  type: predict
  inputs: {model: churn_model, data: features_binned}
  outputs: {data: churn_scores}
  overrides:
    - when: tenure_days < 14
      prediction: false
      name: too new to judge
    - when: plan = 'free' AND probability < 0.9
      prediction: false
```

`when` is an [expression](../reference/expressions.md) that can use every column of the input, and `prediction` and `probability` as the model gave them. The first rule that is true for a row replaces its `prediction`. The probabilities stay as they are.
The column `override` holds the name of the rule, or its expression when it has no name. It's null where the model decided.

An `evaluate` transform measures the model without the rules.

## Expect something of a segment

You often know something about a part of the rows that every good model must find. A `share` check on scored rows says so:

```yaml
datasets:
  ticket_priorities:
    checks:
      - share: {where: brake, expr: prediction = 'urgent', min: 0.9}
```

This check fails when fewer than 90% of the tickets about a brake are predicted as urgent.
To test a new version before it scores anything real, put the check on the result of a `predict` transform that reads your test rows.

## Score a file

To score a few rows that aren't in the project, you need no flow:

1. On the model page, select a version and open the **What if** tab.
1. Under **Score a file**, drop a CSV, Excel (`.xlsx`), or Parquet file, or click **Choose a file**.

You get the same file back with the [columns that a prediction adds](#score-rows). It needs a column for each feature, and other columns pass through. A file can have up to 20 MB and 100,000 rows, and neither the file nor the answer is kept.

A CSV file can use commas, semicolons, or tabs, and also decimal commas or the encoding of Windows. The answer is written in the same way, in UTF-8. When a value doesn't fit the type that the model learned from, the message names it. To read Excel files, the project needs the package `fastexcel`.

You need the `model:read` scope.

## Watch the model once it is in use

A model is only as good as the match between the rows that it scores and the rows that it learned from. See [Watch a model in use](monitor.md) for how to notice drift, and for how to measure the predictions once the truth is known.

## Related pages

- See [Explain a model](explain.md) for which features matter, and to try single rows.
- See [Watch a model in use](monitor.md) for drift and for the quality over time.
- See [Manage model versions](versions.md) to compare versions and to choose the current one.
- See the [transform reference](../reference/transforms.md#evaluate) for every field of the `evaluate` and `predict` transforms.
- See the [check reference](../reference/checks.md) for the `metric`, `share`, and `drift` checks.
- See [Approve a snapshot](../operate/approvals.md) to let a person decide before new scores reach `prod`.
