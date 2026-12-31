---
title: "Train with your own code"
description: "Fit a model in a Python function with a train_python transform, while datenstrecke holds out rows, measures, searches, and keeps versions."
---

A `train` transform fits one estimator class and prepares the features for you.
When that isn't enough, write the fitting as a Python function and run it with a `train_python` transform. Your function decides how features are prepared, which estimator learns, and how it's fitted.
Everything around it stays the same: datenstrecke chooses the columns, measures the model on rows that it didn't learn from, searches for hyperparameters, and keeps each build as a version.

## Write the function

Put the function in a Python file of the project, by convention in the `steps/` folder:

```python title="steps/models.py"
import polars as pl
from sklearn.base import BaseEstimator
from sklearn.compose import make_column_transformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder


def fit_churn(
    features: pl.DataFrame, labels: pl.Series, *, depth: int = 4
) -> BaseEstimator:
    """Boosted trees that give the rare class more weight."""
    text = features.select(pl.col(pl.String)).columns
    encoder = OneHotEncoder(handle_unknown="ignore", sparse_output=False)
    prepare = make_column_transformer((encoder, text), remainder="passthrough")
    trees = HistGradientBoostingClassifier(
        max_depth=depth, class_weight="balanced", random_state=0
    )
    return make_pipeline(prepare, trees).fit(features, labels)
```

The type hints tell datenstrecke what each part is:

| Part of the signature | Meaning |
| --- | --- |
| An argument with the type `pl.DataFrame` | Required. The feature columns. |
| An argument with the type `pl.Series` | Required. The label column. Rows without a label are left out. |
| An argument with the type `datenstrecke.Context` | Optional. The [context of the run](../build/python-steps.mdx#read-the-context-of-the-run). |
| Keyword-only arguments, after the `*` | Settings, which come from `params` and from a search. An argument without a default is required. |
| The return type `BaseEstimator` | Required. The function returns a fitted estimator. |

`BaseEstimator` is the base class of scikit-learn. The estimators of scikit-learn, LightGBM, and XGBoost derive from it, and so does a pipeline.

The function gets numbers and booleans as `Float64`, and strings, categoricals, and enums as `String`. The model gets the columns in the same types when it scores rows. Missing values aren't replaced and text isn't encoded, so do both in the function and return them as a part of the model, such as in a pipeline. A date column causes an error: take [parts of it](../reference/ops.md#date_parts) in a `query` transform, or exclude it.

## Run the function in a flow

Add a `train_python` transform that names the function as `module:function`:

```yaml title="flows/model.yaml"
transforms:
  train_churn:
    type: train_python
    inputs: {data: churn_train}
    outputs: {model: churn_model}
    target: churned
    exclude: [customer_id]
    function: steps.models:fit_churn
    params: {depth: 3}
    validation: {folds: 5}
```

| Field | Description |
| --- | --- |
| `function` | The module path and the function name, separated by a colon. |
| `task` | `classification` or `regression`. The default is `classification`. It decides the metrics and how rows are held out. |
| `params` | The keyword arguments of the function. A value can use `${params.NAME}` and `${run.date}`. |
| `target`, `features`, `exclude`, `validation`, `tune`, `metric`, `calibrate`, `interval`, `seed` | The same as for a [`train` transform](train.md#add-a-train-transform). |

In the Studio, click the plus on the training dataset, choose **train_python** under **Models**, and choose the function in the form. The form lists every function of the project that has the type hints above. Write the function on the **Files** page and save it first.

The function runs more than once in a build: once for the version that is kept, which learns from every row, and once for each holdout, fold, or trial that is measured. Let it depend on its arguments only.

`seed` decides which rows are held out and which parameters a search tries. It doesn't reach your function, so set the `random_state` of your estimator yourself.

## Search for hyperparameters

A search works as it does for a `train` transform, but it always needs a `space`. Each name in it is a keyword argument of the function:

```yaml
train_churn:
  type: train_python
  inputs: {data: churn_train}
  outputs: {model: churn_model}
  target: churned
  exclude: [customer_id]
  function: steps.models:fit_churn
  tune:
    trials: 30
    space:
      depth: {int: [2, 8]}
```

## Write your own estimator

The function can return an estimator class of the project. Derive it from `ClassifierMixin` or `RegressorMixin` and from `BaseEstimator`, and give it `fit` and `predict`. A classifier also needs the attribute `classes_`, and `predict_proba` if it gives probabilities:

```python title="steps/rules.py"
import numpy as np
import polars as pl
from sklearn.base import BaseEstimator, ClassifierMixin


class SilentCustomers(ClassifierMixin, BaseEstimator):
    """Expects everybody to leave who was not seen for some days."""

    def __init__(self, days: int = 30) -> None:
        self.days = days

    def fit(self, features: pl.DataFrame, labels: pl.Series) -> "SilentCustomers":
        self.classes_ = np.unique(labels.to_numpy())
        return self

    def predict(self, features: pl.DataFrame) -> np.ndarray:
        silent = features["days_since_seen"].to_numpy() > self.days
        return self.classes_[silent.astype(int)]


def fit_silent(
    features: pl.DataFrame, labels: pl.Series, *, days: int = 30
) -> BaseEstimator:
    return SilentCustomers(days).fit(features, labels)
```

The classes and functions of the project that a model uses are stored inside the version. A later change to the code doesn't change how an existing version predicts.

## When the model is retrained

Like a `train` transform, a `train_python` transform runs [only on request](train.md#when-a-model-is-retrained) unless you set `rebuild: auto`.
Its fingerprint also covers the module of the function, every project module that it imports, and the lockfile of the project. After a change to one of them, the next build that names the model trains a new version.

## Choose between the ways to train

| Use | When |
| --- | --- |
| [`train_auto`](train-auto.md) | You want to know which algorithm does best. |
| [`train`](train.md) | One estimator class with the standard preparation of the features is enough. |
| `train_python` | You want to prepare features, combine estimators, or fit in your own way, and have the model measured for you. |
| [`python` with a function that returns a `Model`](../build/python-steps.mdx#train-a-model-in-a-function) | The function reads several tables, returns more than the model, or measures the model itself. |

## Related pages

- See [Evaluate and score](evaluate-and-score.md) to measure the model on held-out rows and to use it.
- See [Manage model versions](versions.md) to compare, promote, and roll back versions.
- See the [transform reference](../reference/transforms.md#train_python) for every field of the `train_python` transform.
