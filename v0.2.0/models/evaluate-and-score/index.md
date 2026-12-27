A trained model is a dataset, and two transform types read it. An `evaluate` transform measures the model on rows with a known label. A `predict` transform scores rows and gives a dataset with the predictions. Both take the model on their input `model` and read its current version, so they follow when you train or promote a version.

## Evaluate a model

flows/model.yaml

```yaml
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
- For a classifier: the confusion matrix, for up to 20 classes.
- For a regressor: actual and predicted values.
- For estimators that expose it: the importance of the 20 most important features.

[![The Evaluation tab of a model page with the metrics of the evaluation, a ROC curve, and a calibration curve](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/model-evaluation.png>)](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/model-evaluation.png>)

Evaluate on rows that the model didn't learn from. In the churn example, the `split_customers` transform keeps 20% of the customers out of the training data for this purpose, in the dataset `churn_test`.

## Gate a model with a metric

A `metric` check on the evaluation turns a number into a gate. If the model is worse than the bound, the `evaluate` transform fails, and the transforms that read the evaluation are skipped.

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

flows/model.yaml

```yaml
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
| A regressor | `prediction` |
| A classifier with two classes | `prediction` and `probability`, the probability of the second class |
| A classifier with more classes | `prediction` and one `probability_CLASS` column per class |

The input `data` must hold every feature column of the model. Extra columns, such as an identifier, pass through.

Because `churn_scores` has a [connection](<https://anh0ang.github.io/datenstrecke/v0.2.0/manage/connections/index.md>), the scores are written there, where other systems read them. They are first stored as a snapshot and checked. Only when no blocking check fails does the file in the connection change.

## Watch for drift

A model is only as good as the match between the rows that it scores and the rows that it learned from. A `drift` check on the scores compares the two:

```yaml
datasets:
  churn_scores:
    connection: warehouse
    path: ml/churn_scores.parquet
    checks:
      - drift: {against: churn_model, max_psi: 0.2}
        severity: warn
```

The check computes the population stability index of each shared column and fails when the largest one is greater than `max_psi`. With `severity: warn`, the scores are still published, and a [notification](<https://anh0ang.github.io/datenstrecke/v0.2.0/operate/notifications/index.md>) can tell you to retrain.

## Related pages

- See [Manage model versions](<https://anh0ang.github.io/datenstrecke/v0.2.0/models/versions/index.md>) to compare versions and to choose the current one.
- See the [check reference](<https://anh0ang.github.io/datenstrecke/v0.2.0/reference/checks/index.md>) for the `metric` and `drift` checks.
- See [Approve a snapshot](<https://anh0ang.github.io/datenstrecke/v0.2.0/operate/approvals/index.md>) to let a person decide before new scores reach `prod`.
