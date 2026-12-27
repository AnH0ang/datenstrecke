---
title: "Evaluate and score"
description: "Measure a model on labeled rows with an evaluate transform, and score new rows with a predict transform."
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

- For a classifier with two classes: the ROC curve, the precision and recall curve, and the calibration curve.
- For a classifier: the confusion matrix, for up to 20 classes, and the precision, recall, and F1 score of each class.
- For a regressor: actual and predicted values.
- For estimators that expose it: the importance of the 20 most important features.

![The Evaluation tab of a model page with the metrics of the evaluation, a ROC curve, and a calibration curve](../images/model-evaluation.png)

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

The input `data` must hold every feature column of the model. Extra columns, such as an identifier, pass through.

Because `churn_scores` has a [connection](../manage/connections.md), the scores are written there, where other systems read them.
They are first stored as a snapshot and checked. Only when no blocking check fails does the file in the connection change.

## Watch for drift

A model is only as good as the match between the rows that it scores and the rows that it learned from.
A `drift` check on the scores compares the two:

```yaml
datasets:
  churn_scores:
    connection: warehouse
    path: ml/churn_scores.parquet
    checks:
      - drift: {against: churn_model, max_psi: 0.2}
        severity: warn
```

The check computes the population stability index of each shared column and fails when the largest one is greater than `max_psi`. With `severity: warn`, the scores are still published, and a [notification](../operate/notifications.md) can tell you to retrain.

## Related pages

- See [Manage model versions](versions.md) to compare versions and to choose the current one.
- See the [check reference](../reference/checks.md) for the `metric` and `drift` checks.
- See [Approve a snapshot](../operate/approvals.md) to let a person decide before new scores reach `prod`.
