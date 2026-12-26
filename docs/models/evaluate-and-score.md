---
title: "Evaluate and score"
description: "Measure a model on labeled rows with an evaluate node, and score new rows with a predict node."
---

A trained model is used by two node types.
An `evaluate` node measures the model on rows with a known label. A `predict` node scores rows and gives a dataset with the predictions.
Both read the current version of the model, so they follow when you train or promote a version.

## Evaluate a model

```yaml title="flows/model.yaml"
evaluation:
  type: evaluate
  model: churn_model
  input: split.test
  checks:
    - metric: {name: roc_auc, min: 0.75}
```

| Field | Description |
| --- | --- |
| `model` | The model to measure. |
| `input` | Rows with the true label, in the column that the model predicts. |

The node gives a small dataset with one row per metric. It also records what the **Evaluation** tab of the model page shows:

- For a classifier with two classes: the ROC curve, the precision and recall curve, and the calibration curve.
- For a classifier: the confusion matrix, for up to 20 classes.
- For a regressor: actual and predicted values.
- For estimators that expose it: the importance of the 20 most important features.

![The Evaluation tab of a model page with the metrics of the evaluation node, a ROC curve, and a calibration curve](../images/model-evaluation.png)

Evaluate on rows that the model didn't learn from. In the churn example, the `split` node keeps 20% of the customers out of the training data for this purpose.

## Gate a model with a metric

A `metric` check on the `evaluate` node turns a number into a gate.
If the model is worse than the bound, the node fails, and the nodes that read it are skipped.

```yaml
checks:
  - metric: {name: roc_auc, min: 0.75}
  - metric: {name: roc_auc, min_delta: 0}
```

`min` and `max` compare the metric with a fixed bound. `min_delta` compares it with the current version: with `min_delta: 0`, a new version must be at least as good as the one that it replaces.

## Score rows

```yaml title="flows/model.yaml"
scores:
  type: predict
  model: churn_model
  input: features_binned

scores_export:
  type: sink
  input: scores
  connection: warehouse
  path: ml/churn_scores.parquet
  mode: replace
```

A `predict` node keeps the columns of its input and adds the following columns:

| Model | Added columns |
| --- | --- |
| A regressor | `prediction` |
| A classifier with two classes | `prediction` and `probability`, the probability of the second class |
| A classifier with more classes | `prediction` and one `probability_CLASS` column per class |

The input must hold every feature column of the model. Extra columns, such as an identifier, pass through.

A `sink` node then writes the scores to a [connection](../manage/connections.md), where other systems read them.

## Watch for drift

A model is only as good as the match between the rows that it scores and the rows that it learned from.
A `drift` check on the `predict` node compares the two:

```yaml
scores:
  type: predict
  model: churn_model
  input: features_binned
  checks:
    - drift: {against: churn_model, max_psi: 0.2}
      severity: warn
```

The check computes the population stability index of each shared column and fails when the largest one is greater than `max_psi`. With `severity: warn`, the scores are still published, and a [notification](../operate/notifications.md) can tell you to retrain.

## Related pages

- See [Manage model versions](versions.md) to compare versions and to choose the current one.
- See the [check reference](../reference/checks.md) for the `metric` and `drift` checks.
- See [Approve a snapshot](../operate/approvals.md) to let a person decide before new scores reach `prod`.
