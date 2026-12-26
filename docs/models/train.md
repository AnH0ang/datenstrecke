---
title: "Train a model"
description: "Fit a scikit-learn compatible model with a train node, choose how it's validated, and search for good hyperparameters."
---

A `train` node fits a model on a dataset.
It works with any estimator that follows the scikit-learn interface, such as the estimators of scikit-learn, LightGBM, and XGBoost.
Each build of the node becomes a new version of the model, with its metrics, its parameters, and a record of the data that it learned from.

## Add a train node

The following node trains a gradient boosting classifier on the `train` part of a split:

```yaml title="flows/model.yaml"
split:
  type: split
  input: features_binned
  into: {train: 0.8, test: 0.2}
  by: [customer_id]
  seed: 7

churn_model:
  type: train
  input: split.train
  target: churned
  exclude: [customer_id]
  estimator: lightgbm.LGBMClassifier
  params: {n_estimators: 200, learning_rate: 0.05}
  validation: {holdout: 0.2}
```

| Field | Description |
| --- | --- |
| `input` | The training dataset. |
| `target` | The label column. Rows without a label are left out. |
| `estimator` | The import path of the estimator class, such as `sklearn.linear_model.LogisticRegression`. |
| `features` | The feature columns. If you leave it out, every column except the target is a feature. |
| `exclude` | Columns to leave out, such as an identifier. Use `features` or `exclude`, not both. |
| `params` | The arguments for the estimator class. |
| `validation` | How the metrics of the version are measured. |
| `tune` | A search for good hyperparameters. |
| `metric` | The metric to optimize and to compare versions by. |
| `seed` | The random seed. The default is `0`. |

In the Studio, click **Add node**, choose **train**, and fill in the same fields in the form.

The estimator must be installed in the [Python environment](../concepts/projects.md#the-python-environment) of the project. The `ml` extra of the `datenstrecke` package brings scikit-learn and LightGBM.

## Split the data first

A `split` node divides rows into named parts.
With `by`, rows that share a key land in the same part on every build, even when new rows arrive. This keeps a customer from moving between the training data and the test data.
Without `by`, the node assigns rows by their position.

The fractions in `into` must sum to 1. Other nodes read the parts as `split.train` and `split.test`.

## How features are prepared

You don't have to encode features by hand. The `train` node prepares each feature column by its type:

| Column type | Preparation |
| --- | --- |
| Numbers and booleans | Missing values are replaced with the median. |
| Strings, categoricals, and enums | One-hot encoded. Categories in fewer than 1% of the rows are grouped, and a category that the model has never seen is treated like a rare one. |

The preparation is fitted with the estimator and stored inside the model, so scoring applies the same steps.
A column of another type, such as a date, causes an error that names the column. Turn it into a number or a category in a `query` node, or exclude it.

## Choose how the model is validated

The metrics of a version come from rows that the model didn't learn from. The `validation` field decides which rows:

| Setting | Meaning |
| --- | --- |
| `{holdout: 0.2}` | Hold out a share of the training rows. This is the default. For a classifier, the share is stratified by the label. |
| `{folds: 5}` | Cross-validate with 2 to 20 folds and average the metrics. |
| `{input: NODE}` | Measure on another dataset, such as a later period. |

After the metrics are measured, the version that is kept learns from every row of the input.

## Search for hyperparameters

To let datenstrecke search for good parameters, add `tune` with a search space:

```yaml
churn_model:
  type: train
  input: split.train
  target: churned
  estimator: lightgbm.LGBMClassifier
  params: {n_estimators: 200}
  tune:
    trials: 30
    timeout: 20m
    space:
      learning_rate: {float: [0.01, 0.3], log: true}
      num_leaves: {int: [15, 127]}
      boosting_type: {choice: [gbdt, dart]}
```

Each trial measures one combination with the validation that you chose. The search optimizes the `metric` of the node and stops after `trials` trials or after `timeout`, whichever comes first. The best combination is merged into `params` for the final fit.

## Metrics

The engine computes the usual metrics for the task of the estimator:

| Task | Metrics | Default for `metric` |
| --- | --- | --- |
| Classification | `roc_auc`, `average_precision`, `f1`, `precision`, `recall`, `accuracy`, `log_loss` | `roc_auc` |
| Regression | `rmse`, `mae`, `r2` | `rmse` |

`average_precision` is available for a classifier with two classes.

## When a model is retrained

A `train` node is rebuilt only on request. A build of everything that is stale keeps the current version, even when the training data changed, because a new version of a model is a decision.

To train a new version, do one of the following:

- In the Studio, go to **Models** and click **Retrain** in the row of the model.
- In the plan dialog of a build, select the **Also rebuild** checkbox of the model.
- On the command line, name the node: `datenstrecke build churn_model`.
- In a [trigger](../operate/triggers.md), list the node under `build`.

To retrain a model whenever its inputs change, set `rebuild: auto` on the node.

## Related pages

- See [Evaluate and score](evaluate-and-score.md) to measure the model on held-out rows and to use it.
- See [Manage model versions](versions.md) to compare, promote, and roll back versions.
- See the [node reference](../reference/nodes.md#train) for every field of the `train` node.
