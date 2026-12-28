---
title: "Train a model"
description: "Fit a scikit-learn compatible model with a train transform, choose how it's validated, search for good hyperparameters, and balance rare classes."
---

A `train` transform learns from one dataset and writes the fitted model to another.
It works with any estimator that follows the scikit-learn interface, such as the estimators of scikit-learn, LightGBM, and XGBoost.
Each build of the transform becomes a new version of the model, with its metrics, its parameters, and a record of the data that it learned from.

If you don't know yet which algorithm to use, start with a [`train_auto` transform](train-auto.md), which compares several.
If no column says what is right, look for [clusters](clusters.md) or for [anomalies](anomalies.md) instead. To say how numbers go on over time, [forecast them](forecast.md).

## Add a train transform

The following transforms divide a dataset and train a gradient boosting classifier on the `train` part:

```yaml title="flows/model.yaml"
transforms:
  split_customers:
    type: split
    inputs: {data: features_binned}
    outputs: {train: churn_train, test: churn_test}
    into: {train: 0.8, test: 0.2} # (1)!
    by: [customer_id] # (2)!
    seed: 7

  train_churn:
    type: train
    inputs: {data: churn_train}
    outputs: {model: churn_model}
    target: churned
    exclude: [customer_id] # (3)!
    estimator: lightgbm.LGBMClassifier
    params: {n_estimators: 200, learning_rate: 0.05}
    validation: {holdout: 0.2} # (4)!
```

1.  The names of the parts are the output ports of the transform.
2.  A customer stays in the same part on every build. See [Split the data first](#split-the-data-first).
3.  An identifier says nothing about new customers, so the model must not learn from it.
4.  A fifth of `churn_train` measures the version. The rows of `churn_test` stay unseen until you [evaluate the model](evaluate-and-score.md).

The `train_churn` transform reads the dataset `churn_train` on its input `data` and writes the model `churn_model` on its output `model`.

| Field | Description |
| --- | --- |
| `inputs` | `data` is the training dataset. `validation` is an optional dataset that measures the model. |
| `outputs` | `model` is the dataset that holds the model. |
| `target` | The label column. Rows without a label are left out. |
| `estimator` | The import path of the estimator class, such as `sklearn.linear_model.LogisticRegression`. |
| `features` | The feature columns. If you leave it out, every column except the target is a feature. |
| `exclude` | Columns to leave out, such as an identifier. Use `features` or `exclude`, not both. |
| `prepare` | How [single features become numbers](features.md#set-up-single-columns). |
| `select` | Whether only the [columns that matter](features.md#keep-only-the-columns-that-matter) are kept. |
| `params` | The arguments for the estimator class. |
| `early_stopping` | Whether boosted trees [find out how many are enough](#stop-boosted-trees-early). |
| `validation` | How the metrics of the version are measured. |
| `tune` | A search for good hyperparameters. |
| `metric` | The metric to optimize and to compare versions by. |
| `balance`, `weight` | How [rare classes and important rows](#give-some-rows-more-weight) count more. |
| `monotonic` | Features with which the prediction [only rises or only falls](#keep-a-feature-monotonic). |
| `calibrate` | Whether the [probabilities are corrected](#correct-the-probabilities). |
| `interval` | The share of the true values that the [range around a prediction](#add-a-range-to-each-prediction) holds. |
| `learning_curve` | Whether to find out if more rows would help. |
| `seed` | The random seed. The default is `0`. |

In the Studio, click the plus on the training dataset, choose **train** under **Models**, and fill in the same fields in the form. The last fields of the table are under **Weights, limits and certainty**.

The form offers the usual estimators: LightGBM, XGBoost, CatBoost, random forest, extra trees, decision tree, logistic, ridge and linear regression, lasso, support vector machine, nearest neighbors, neural network, and a baseline that ignores the features. Any other class works by its import path.

The estimator must be installed in the [Python environment](../concepts/projects.md#the-python-environment) of the project. The `ml` extra of the `datenstrecke` package brings scikit-learn and LightGBM. For XGBoost and CatBoost, add the package `xgboost` or `catboost` to the project.

## Split the data first

A `split` transform divides rows into named parts.
Each part is an output port, and the transform writes one dataset per part: `churn_train` and `churn_test` in the example.
With `by`, rows that share a key land in the same part on every build, even when new rows arrive. This keeps a customer from moving between the training data and the test data.
Without `by`, the transform assigns rows by their position.

If the model predicts the future, divide the rows by time instead. With `order`, the first part gets the oldest rows and the last part the newest ones:

```yaml
split_demand:
  type: split
  inputs: {data: demand_features}
  outputs: {train: demand_train, test: demand_test}
  into: {train: 0.8, test: 0.2}
  order: day
```

The fractions in `into` must sum to 1.

## How features are prepared

You don't have to encode features by hand. The transform prepares each feature column by its type: it fills in missing values, gives each frequent category a column, and takes the year, the month, and other parts of a date.
What it learns for that, such as a median, comes only from the rows that the model learns from.

To fill a column in another way, to encode a category by the target, or to learn from the words of a text, see [Prepare features](features.md).

## Choose how the model is validated

The metrics of a version come from rows that the model didn't learn from. You decide which rows:

| Setting | Meaning |
| --- | --- |
| `validation: {holdout: 0.2}` | Hold out a share of the training rows. This is the default. For a classifier, the share is stratified by the label. |
| `validation: {folds: 5}` | Cross-validate with 2 to 20 folds and average the metrics. The **Training** tab of the model page shows each metric with its spread over the folds. |
| A dataset on the input `validation` | Measure on another dataset, such as a later period. |

By default, rows are held out at random. Two fields change that, for a holdout and for folds:

| Field | Rows are divided | Use it when |
| --- | --- | --- |
| `order: COLUMN` | By time. The model is measured on rows that are later than all that it learned from. With folds, each fold learns from what came before it. Rows of the same moment stay together. | The model predicts the future. Random rows would let it learn from days that follow the ones that it's measured on. |
| `by: [COLUMNS]` | By key. All rows with the same key are either learned from or measured on. | Several rows belong to the same customer, bike, or machine. Random rows would let the model recognize them. |

```yaml
train_churn:
  type: train
  inputs: {data: churn_train}
  outputs: {model: churn_model}
  target: churned
  estimator: lightgbm.LGBMClassifier
  validation: {folds: 5, by: [household_id]}
```

These columns tell nothing about new rows, so they aren't features unless you name them in `features`.

To measure on another dataset, name it in `inputs` and leave the `validation` field out:

```yaml
train_churn:
  type: train
  inputs: {data: churn_train, validation: churn_recent}
  outputs: {model: churn_model}
  target: churned
  estimator: lightgbm.LGBMClassifier
```

After the metrics are measured, the version that is kept learns from every row of the input `data`.

## Search for hyperparameters

To let datenstrecke search for good parameters, add `tune`:

```yaml
train_churn:
  type: train
  inputs: {data: churn_train}
  outputs: {model: churn_model}
  target: churned
  estimator: lightgbm.LGBMClassifier
  tune: {trials: 30, timeout: 20m}
```

Each estimator that the form offers has a space with the values that usually matter. A parameter that you set in `params` keeps its value. The form shows the space, and **Try other values** copies it into the transform so that you can change it.

For another estimator, or for values of your own, add a `space`:

```yaml
train_churn:
  type: train
  inputs: {data: churn_train}
  outputs: {model: churn_model}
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

To see what the search tried, open the page of the model and click the **Training** tab. See [Read the leaderboard](train-auto.md#read-the-leaderboard).

The search optimizes the `metric` of the transform and stops after `trials` trials or after `timeout`, whichever comes first. The best combination is merged into `params` for the final fit.

The best of many trials is partly a lucky one, so its own score is too good. The rows that give the metrics of the version are therefore kept away from the search:

| Setting | Gives the metrics | Compares the trials |
| --- | --- | --- |
| `validation: {holdout: 0.2}` | The held-out share | The same share again, taken from the rest |
| `validation: {folds: 5}` | One of the folds, instead of the average of all | Cross-validation with 5 folds on the rest |
| A dataset on the input `validation` | That dataset | A fifth of the training rows |

Because one fold alone gives a less certain number, measure a tuned model on a test dataset as well, with an [`evaluate` transform](evaluate-and-score.md#evaluate-a-model).

## Stop boosted trees early

LightGBM, XGBoost, and CatBoost add one tree after the other. With too few, the model misses something, and with too many, it learns the training rows by heart. `early_stopping` finds the number by itself:

```yaml
train_churn:
  type: train
  inputs: {data: churn_train}
  outputs: {model: churn_model}
  target: churned
  estimator: lightgbm.LGBMClassifier
  early_stopping: 50
```

Some of the rows that the model may learn from are held out, by the same rule as in [`validation`](#choose-how-the-model-is-validated): the share in `holdout`, or a fifth with folds. Trees are added until 50 more of them do no better on these rows. Then the model learns from all rows, with the number of trees that did best.
These rows are never the ones that give the metrics, and the preparation of the features doesn't see them either.

- `n_estimators` in `params`, or `iterations` for CatBoost, becomes the limit. Without it, the limit is 1,000 trees.
- The trees watch the loss that they learn by, and not the `metric` of the transform.
- A search with the usual values no longer tries numbers of trees. Each trial finds its own, so a smaller learning rate gets the trees that it needs.
- Every fit happens twice, which takes longer with few trees and less time than a search for the number.

In a `train_auto` transform, only the boosted trees stop early. The other algorithms don't change.

## Metrics

The engine computes the usual metrics for the task of the estimator:

| Task | Metrics | Default for `metric` |
| --- | --- | --- |
| Classification | `roc_auc`, `average_precision`, `f1`, `precision`, `recall`, `accuracy`, `balanced_accuracy`, `mcc`, `log_loss`, `brier` | `roc_auc` |
| Regression | `rmse`, `mae`, `mape`, `r2` | `rmse` |

- `average_precision` and `brier` are available for a classifier with two classes.
- `balanced_accuracy` is the average recall of all classes, and `mcc` is a correlation from -1 to 1. Both stay honest when one class is rare.
- `mape` is the average error as a share of the true value. It's left out when a true value is 0.

For a classifier, the **Training** tab also shows the precision, recall, and F1 score of each class.

An `evaluate` transform can add [`profit`](evaluate-and-score.md#say-what-errors-cost) and the [fairness](evaluate-and-score.md#check-that-groups-are-treated-alike) of a model as metrics.

If the metrics look too good or too bad to be true, the model page [warns you](evaluate-and-score.md#read-the-warnings).

### Use a metric of your own

A metric can be a function of the project. It takes the rows that the model didn't learn from, with the columns that a prediction adds, and returns a number. All columns of the dataset are there, also the ones that are no features:

```python title="steps/metrics.py"
import polars as pl
from datenstrecke import Loss


def saved(rows: pl.DataFrame) -> float:
    """What is saved when everybody above a risk of 30% gets an offer."""
    asked = rows.filter(pl.col("probability") > 0.3)
    return asked["churned"].sum() * 60.0 - asked.height * 10


def missed(rows: pl.DataFrame) -> Loss:
    """The customers that left without a warning."""
    return rows.filter(pl.col("churned") & ~pl.col("prediction")).height
```

The return type says which value is better: with `float`, more is better, and with `datenstrecke.Loss`, less is better. Name the function in `metric`:

```yaml
train_churn:
  type: train
  inputs: {data: churn_train}
  outputs: {model: churn_model}
  target: churned
  estimator: lightgbm.LGBMClassifier
  metric: steps.metrics:saved
```

The search optimizes it, and versions are compared by it under the name `saved`. A change to its code counts as a change to the transform.

## Give some rows more weight

When one class is rare, a model can reach a high accuracy and never find it. `balance` changes how the classes count while the model learns:

| Value | What it does |
| --- | --- |
| `weights` | Rows of rare classes count more, so that every class counts the same in all. |
| `oversample` | Repeats rows of rare classes until every class has as many. |
| `smote` | Makes up rows of rare classes: each lies between two similar ones. |

Start with `weights`. The other two are for estimators that take no weights, such as nearest neighbors and neural networks. Rows are only added to what the model learns from, so the metrics always come from real rows.

All three make the model predict rare classes more often than they happen. If you use the probabilities, also [correct them](#correct-the-probabilities).

To decide about each row yourself, name a column with numbers in `weight`, such as one that is smaller for older rows. It works together with `balance` and is no feature.

## Keep a feature monotonic

Sometimes you know which way a feature must work: a longer silence never makes a customer more loyal. Noise in the data can teach a model the opposite for some values. `monotonic` rules that out:

```yaml
train_churn:
  type: train
  inputs: {data: churn_train}
  outputs: {model: churn_model}
  target: churned
  estimator: lightgbm.LGBMClassifier
  monotonic: {days_since_seen: increasing, n_purchases: decreasing}
```

With all other features unchanged, the probability of the second class, or the predicted number, then never falls as `days_since_seen` rises.
This works for numeric features and for estimators that are made of trees, in a regression or for two classes.

## Correct the probabilities

A classifier can rank rows well and still be wrong about how likely something is. On the page of the model, the calibration curve of an evaluation shows it.
With `calibrate`, a fifth of the training rows is held out to learn how far off the probabilities are. The model then learns from every row, and its probabilities are corrected:

| Value | Correction | Use it |
| --- | --- | --- |
| `sigmoid` | A smooth curve with two parameters | With few rows |
| `isotonic` | Any curve that only rises | From about 1,000 rows on |

## Add a range to each prediction

A single number says nothing about its certainty. With `interval`, a regression also gives a range:

```yaml
train_demand:
  type: train
  inputs: {data: demand_train}
  outputs: {model: demand_model}
  target: trips
  estimator: lightgbm.LGBMRegressor
  interval: 0.9
```

A [`predict` transform](evaluate-and-score.md#score-rows) then adds `prediction_low` and `prediction_high`. The range holds the true value in about 90% of the cases.

It's learned from the errors on the rows that measure the model, separately for small and large predictions, so it's wider where the model is less certain. The more rows are held out, the better it fits, and `folds` use all of them. To see whether the range keeps its promise on new rows, look at `interval_coverage` and `interval_width` in an evaluation.

## Find out whether more rows would help

```yaml
train_churn:
  type: train
  inputs: {data: churn_train}
  outputs: {model: churn_model}
  target: churned
  estimator: lightgbm.LGBMClassifier
  learning_curve: true
```

With `learning_curve: true`, the transform also fits the model on a tenth, a quarter, half, three quarters, and all of the rows, and measures each on the rows that were held out. The **Versions** tab then shows the metric against the number of rows:

- If the curve still rises at its end, more rows are worth collecting.
- If it's flat, better features help more than more rows.

The five extra fits make the training take longer.

## When a model is retrained

A `train` transform runs only on request. A build of everything that is stale keeps the current version, even when the training data changed, because a new version of a model is a decision.

To train a new version, do one of the following:

- In the Studio, go to **Models** and click **Retrain** in the row of the model.
- In the plan dialog of a build, select the **Also run** checkbox of the `train` transform.
- On the command line, name the model: `datenstrecke build churn_model`.
- In a [trigger](../operate/triggers.md), list the model under `build`.

To retrain a model whenever its inputs change, set `rebuild: auto` on the transform.

## Related pages

- See [Compare algorithms](train-auto.md) to let several algorithms compete.
- See [Train with your own code](train-python.md) to fit the model in a Python function.
- See [Evaluate and score](evaluate-and-score.md) to measure the model on held-out rows and to use it.
- See [Manage model versions](versions.md) to compare, promote, and roll back versions.
- See the [transform reference](../reference/transforms.md#train) for every field of the `train` transform.
