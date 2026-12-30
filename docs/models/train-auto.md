---
title: "Compare algorithms"
description: "Let a train_auto transform compare several algorithms on the same rows, search for their parameters, combine the best ones, and keep the winner."
---

Nobody knows beforehand which algorithm suits a dataset best.
A `train_auto` transform tries several of them on the same rows, ranks them on a leaderboard, and fits the winner. The result is a model like any other, with versions, checks, and scores.

## Add a train_auto transform

```yaml title="flows/model.yaml"
transforms:
  train_churn:
    type: train_auto
    inputs: {data: churn_train}
    outputs: {model: churn_model}
    target: churned
    exclude: [customer_id]
    task: classification
    preset: quick
```

In the Studio, click the plus on the training dataset, choose **train_auto** under **Models**, and choose the target.

| Field | Description |
| --- | --- |
| `task` | `classification` or `regression`. The default is `classification`. |
| `preset` | What is compared, and how long it is searched. |
| `algorithms` | Compare these algorithms instead of the ones of the preset. |
| `ensemble` | Whether the best three also compete together. |
| `tune` | `trials` and `timeout` of the search, instead of the ones of the preset. |

All other fields are the same as for a [`train` transform](train.md), such as `prepare`, `validation`, `metric`, `balance`, `monotonic`, and `interval`. Each algorithm gets the [features prepared](features.md) in the way that suits it.

## Choose a preset

| Preset | Algorithms | Search | Ensemble |
| --- | --- | --- | --- |
| `quick` | A linear model, a random forest, and LightGBM | None | None |
| `interpretable` | A linear model, the lasso, and a small decision tree | 20 trials each | None |
| `best` | Every algorithm that the project has installed | 20 trials each | A stack |

Start with `quick`. It answers in seconds whether the columns say anything about the target.
Use `best` when the columns are settled. With many rows it can take hours, so set a `timeout` in `tune`.

A preset leaves out what can't work:

- XGBoost and CatBoost, until you [add them to the project](../concepts/projects.md#the-python-environment). They aren't part of the `ml` extra.
- Support vector machines and nearest neighbors, when there are more than 10,000 rows. They take very long then.
- Algorithms that don't support `weight`, `balance: weights`, or `monotonic`, when you use one of these fields.

## Choose the algorithms yourself

Name the algorithms to compare. The preset then still decides about the search and the ensemble:

```yaml
train_churn:
  type: train_auto
  inputs: {data: churn_train}
  outputs: {model: churn_model}
  target: churned
  preset: best
  algorithms: [lightgbm, random_forest, linear]
  tune: {trials: 40, timeout: 30m}
```

| Name | Classification | Regression |
| --- | --- | --- |
| `linear` | Logistic regression | Ridge regression |
| `lasso` | Logistic regression that drops columns | Lasso |
| `decision_tree` | Decision tree | Decision tree |
| `random_forest` | Random forest | Random forest |
| `extra_trees` | Extra trees | Extra trees |
| `lightgbm` | LightGBM | LightGBM |
| `xgboost` | XGBoost | XGBoost |
| `catboost` | CatBoost | CatBoost |
| `svm` | Support vector machine | Support vector machine |
| `knn` | Nearest neighbors | Nearest neighbors |
| `neural_net` | Neural network with one hidden layer | Neural network with one hidden layer |
| `baseline` | The most frequent class | The mean |

Add `baseline` to see how much better the others are than a guess.

Each algorithm searches a space that suits it. Its first trial is the algorithm as it comes, so a short search never makes it worse.
The `timeout` counts for all algorithms together. Each one gets at least one trial. To search in a space of your own, use a [`train` transform](train.md#search-for-hyperparameters) with the algorithm that won.

An algorithm that fails is left out, and the log of the transform says why.

## Combine the best ones

With `ensemble`, the three best candidates enter the comparison once more, together:

| Value | What it does |
| --- | --- |
| `blend` | Takes the average of what the three say. |
| `stack` | Fits a small model on top, which learns how far to trust each of them. |
| `none` | Doesn't combine them, also when the preset would. |

An ensemble only becomes the model when it does better than each candidate alone. It takes longer to score rows, and nobody can read it, so the `interpretable` preset has none.

## Read the leaderboard

On the page of the model, click the **Training** tab.

![The Training tab of a model page, with a leaderboard of six candidates and the spread of each over the folds, and two plots of the parameter search](../images/model-training.png)

Each row is a candidate with its score, the spread of its score over the folds, and the time that it took. Click a row to see its other metrics and its parameters. When the spreads of two candidates overlap a lot, their order can be chance, and the simpler one is the better choice.

Below the leaderboard, the parameter search shows two plots for each algorithm:

- **Progress** shows every trial and the best score so far. If the line still rises at the end, more trials can help.
- **By parameter** shows where the good trials lie. If they gather at an edge, try a wider range with a `train` transform.

## Why the version has another score

The candidates are compared on rows that were held out for that. The best of many candidates is partly a lucky one, so its score on these rows is too good.
The metrics of the version therefore come from other rows, which no candidate has seen:

| Setting | Gives the metrics | Compares the candidates |
| --- | --- | --- |
| `validation: {holdout: 0.2}` | The held-out share | The same share again, taken from the rest |
| `validation: {folds: 5}` | One of the folds | Cross-validation with 5 folds on the rest |
| A dataset on the input `validation` | That dataset | A fifth of the training rows |

After the metrics are measured, the winner learns from every row of the input `data`.

## Related pages

- See [Train a model](train.md) for the fields that every way of training shares.
- See [Manage model versions](versions.md) to compare versions and to get the training code of one.
- See the [transform reference](../reference/transforms.md#train_auto) for every field of the `train_auto` transform.
