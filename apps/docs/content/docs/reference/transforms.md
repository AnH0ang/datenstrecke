---
title: "Transforms"
description: "Every field and every port of every transform type: query, single ops such as join and group_by, sql, python, split, train, train_auto, train_python, train_clusters, train_anomalies, train_forecast, predict, forecast, evaluate, and sync."
---

A transform is an entry under `transforms` in a flow file. It reads datasets and writes datasets.
Its `type` field decides which ports and which other fields it has.
A field that a transform type doesn't know is an error. For a type or a dataset that doesn't exist, the check suggests the closest match. For a port that a type doesn't have, it lists the ports of the type.

## Common fields

Every transform accepts the following fields.

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `type` | string | | Required. The transform type. |
| `description` | string | | Markdown, shown on the canvas and found by the search. |
| `group` | string | | Draws a frame around the nodes that share the value. `sales/cleaning` is the group `cleaning` in the group `sales`. |
| `inputs` | mapping | | Maps each input port to the dataset that it reads. |
| `outputs` | mapping | | Required. Maps each output port to the dataset that it writes. At least one entry. |
| `rebuild` | `auto` or `explicit` | | `explicit` runs the transform only when it, or one of its outputs, is a build target. |
| `enabled` | boolean | `true` | `false` leaves the transform out of every build, also when it's a target. What it wrote before stays, and what reads that uses it. |
| `pool` | string | `default` | The worker pool that runs the transform. |
| `timeout` | duration | | The longest run time, such as `30m`. |
| `retries` | integer | `2` | Extra attempts after an infrastructure failure. |

None of `description`, `group`, `rebuild`, `enabled`, `pool`, `timeout`, and `retries` is part of the fingerprint, so changing one doesn't run the transform again.

A duration is a whole number with a unit: `s`, `m`, `h`, `d`, or `w`. Examples: `90s`, `30m`, `2d`.

## Ports

The keys of `inputs` and `outputs` are the ports of the transform, and the values are names of datasets.
Nothing else in a transform names a dataset: ops, SQL statements, and function arguments refer to ports.

| Type | Input ports | Output ports |
| --- | --- | --- |
| [`query`](#query) | `data`, and any others that you name | `data`, and one for each output that an op names |
| [`filter`](#single-ops) | `data` | `data`, and optionally `rest` |
| [`sort`, `top`, `limit`, `sample`, `unique`, `group_by`, `window`, `pivot`, `unpivot`, `transpose`, `resample`](#single-ops) | `data` | `data` |
| [`join`](#single-ops) | `data` and `other` | `data`, and optionally `unmatched` and `unmatched_other` |
| [`join_asof`, `join_fuzzy`, `join_near`, `join_area`, `compare_rows`](#single-ops) | `data` and `other` | `data` |
| [`concat`](#single-ops) | `data`, and any others that you name | `data` |
| [`sql`](#sql) | Any that you name. At least one. | `data` |
| [`python`](#python) | The arguments of the function | The results of the function |
| [`split`](#split) | `data` | One for each part in `into` |
| [`train`](#train) | `data`, and optionally `validation` | `model` |
| [`train_auto`](#train_auto) | `data`, and optionally `validation` | `model` |
| [`train_python`](#train_python) | `data`, and optionally `validation` | `model` |
| [`train_clusters`](#train_clusters) | `data` | `model` |
| [`train_anomalies`](#train_anomalies) | `data` | `model` |
| [`train_forecast`](#train_forecast) | `data` | `model` |
| [`predict`](#predict) | `model` and `data` | `data` |
| [`forecast`](#forecast) | `model` and `data`, and optionally `future` | `data` |
| [`evaluate`](#evaluate) | `model` and `data` | `evaluation` |
| [`sync`](#sync) | `data` | `data` |

The following rules hold for every type:

- Every output port needs a dataset, and every required input port too. An optional output is written only when you give it a dataset.
- An input port takes one kind: a table, or a model for the `model` inputs and for function arguments with the type `Model`.
- A dataset is written by one transform only. Naming it in `outputs` creates it, so it needs no entry under `datasets`.
- A transform can't read a dataset that is written with the mode `append` or `merge`. See [Write to a connection](datasets.md#write-to-a-connection).

## query

Transforms a table with an ordered list of ops.

```yaml
join_features:
  type: query
  inputs: {data: customers, activity: activity}
  outputs: {data: features}
  ops:
    - join: {with: activity, on: [customer_id], how: left}
    - drop: [email, signup_date]
```

| Port | Kind | Description |
| --- | --- | --- |
| Input `data` | Table | Required. The dataset that the ops start from. |
| Other inputs | Table | The datasets that `concat`, `compare_rows`, and the `join` ops refer to in `with`. You choose the port names. |
| Output `data` | Table | The result of the last op. |
| Other outputs | Table | The rows that an op leaves out: `rest` of a [`filter`](ops.md#filter), and `unmatched` and `unmatched_with` of a [`join`](ops.md#join). |

| Field | Type | Description |
| --- | --- | --- |
| `ops` | list | Required. The ops, applied in order to the input `data`. See the [op reference](ops.md). |

## Single ops

`filter`, `sort`, `top`, `limit`, `sample`, `unique`, `group_by`, `window`, `pivot`, `unpivot`, `transpose`, `resample`, `join`, `join_asof`, `join_fuzzy`, `join_near`, `join_area`, `concat`, and `compare_rows` are ops of the [query builder](../build/transform-data.mdx) and also transforms of their own.
A transform of these types has the settings of the [op](ops.md) with the same name, and gives the same rows:

```yaml
add_customers:
  type: join
  inputs: {data: orders, other: customers}
  outputs: {data: orders_full, unmatched: orders_without_customer}
  on: [customer_id]
  how: inner
```

```yaml
sum_up:
  type: group_by
  inputs: {data: orders}
  outputs: {data: customer_totals}
  by: [customer_id]
  agg: {spend: SUM(amount), last_order: MAX(ts)}
```

Only what names a port is different, because the transform has the port itself:

| Type | Differences from the op |
| --- | --- |
| [`filter`](ops.md#filter) | The condition stands in `where`. For the other rows, give the output `rest` a dataset. |
| [`sort`](ops.md#sort) | The terms stand in `order`. |
| [`limit`](ops.md#limit) | The number stands in `rows`. |
| [`join`](ops.md#join) | There is no `with`: the second table is the input `other`. For rows without a match, give the outputs `unmatched` and `unmatched_other` a dataset. |
| [`join_asof`](ops.md#join_asof), [`join_fuzzy`](ops.md#join_fuzzy), [`join_near`](ops.md#join_near), [`join_area`](ops.md#join_area), [`compare_rows`](ops.md#compare_rows) | There is no `with`: the second table is the input `other`. |
| [`concat`](ops.md#concat) | There is no `with`: the rows of all inputs besides `data` are appended, in their order. |
| [`top`](ops.md#top), [`sample`](ops.md#sample), [`unique`](ops.md#unique), [`group_by`](ops.md#group_by), [`window`](ops.md#window), [`pivot`](ops.md#pivot), [`unpivot`](ops.md#unpivot), [`transpose`](ops.md#transpose), [`resample`](ops.md#resample) | None. |

## sql

Transforms data with one Polars SQL statement.

```yaml
rate_by_plan:
  type: sql
  inputs: {f: features}
  outputs: {data: churn_by_plan}
  query: |
    SELECT plan, COUNT(*) AS customers
    FROM f
    GROUP BY plan
```

| Port | Kind | Description |
| --- | --- | --- |
| Inputs | Table | At least one. Each port is a table name in the statement. |
| Output `data` | Table | The result of the statement. |

| Field | Type | Description |
| --- | --- | --- |
| `query` | string | Required. One Polars SQL statement. It can use `${params.NAME}` and `${run.date}`. |

## python

Runs a Python function: its own, in the field `code`, or one of the project, in the field `function`. See [Write a Python transform](../build/python-steps.mdx).

```yaml
keep_active:
  type: python
  inputs: {features: features}
  outputs: {data: active}
  code: |
    import polars as pl


    def keep_active(features: pl.LazyFrame) -> pl.LazyFrame:
        return features.filter(pl.col("n_events") > 0)
```

```yaml
bin_recency:
  type: python
  inputs: {features: features}
  outputs: {data: features_binned}
  function: steps.features:bin_recency
  params: {edges: [7, 30, 90]}
```

| Port | Kind | Description |
| --- | --- | --- |
| Inputs | Table or model | One for each argument of the function with the type `pl.LazyFrame`, `pl.DataFrame`, or `Model`. The port is the name of the argument. |
| Outputs | Table or model | A function that returns one result has one port: `data` for a frame, `model` for a `Model`. A function that returns a `TypedDict` has one port for each field. |

| Field | Type | Description |
| --- | --- | --- |
| `code` | string | Python code. The transform runs its last function with type hints. |
| `function` | string | A function of the project, as `MODULE:FUNCTION`. |
| `params` | mapping | The keyword arguments of the function. A value can use `${params.NAME}` and `${run.date}`. |

Give either `code` or `function`. Variables such as `${params.NAME}` aren't replaced inside `code`. Pass them through `params`, or read them from the [context of the run](../build/python-steps.mdx#read-the-context-of-the-run).

## split

Divides rows into named parts.

```yaml
split_customers:
  type: split
  inputs: {data: features_binned}
  outputs: {train: churn_train, test: churn_test}
  into: {train: 0.8, test: 0.2}
  by: [customer_id]
  seed: 7
```

| Port | Kind | Description |
| --- | --- | --- |
| Input `data` | Table | Required. The dataset to divide. |
| Outputs | Table | One for each part in `into`. The port is the name of the part. |

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `into` | mapping | | Required. Maps each part name to its fraction. At least two parts, and the fractions sum to 1. |
| `by` | list | | Key columns. Rows with the same key land in the same part on every build. |
| `order` | string | | A column with the time. The first part gets the oldest rows. Rows of the same moment land in the same part. Not together with `by`. |
| `seed` | integer | `0` | Changes the assignment. |

Without `by` and `order`, rows are assigned by their position.

## train

Fits a model. See [Train a model](../models/train.md).

```yaml
train_churn:
  type: train
  inputs: {data: churn_train}
  outputs: {model: churn_model}
  target: churned
  exclude: [customer_id]
  estimator: lightgbm.LGBMClassifier
  params: {n_estimators: 200, learning_rate: 0.05}
  validation: {holdout: 0.2}
```

| Port | Kind | Description |
| --- | --- | --- |
| Input `data` | Table | Required. The training dataset. |
| Input `validation` | Table | Optional. A dataset that measures the model, in the place of the `validation` field. |
| Output `model` | Model | The fitted model. Each build is a version. |

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `target` | string | | Required. The label column. |
| `estimator` | string | | Required. The import path of a scikit-learn compatible class. |
| `features` | list | | Feature columns. Empty means every column except the target. |
| `exclude` | list | | Columns to leave out. Not together with `features`. |
| `prepare` | mapping | | Maps a feature to how it becomes a number. See [below](#prepare). |
| `select` | integer or `useful` | | Learns from this many of the best prepared columns only, or from [those that say more than chance](../models/features.md#keep-only-the-columns-that-matter). |
| `params` | mapping | | Arguments for the class. |
| `early_stopping` | integer | | LightGBM, XGBoost, and CatBoost stop when so many more trees do no better on [rows that are held out for it](../models/train.md#stop-boosted-trees-early). |
| `validation` | mapping | `{holdout: 0.2}` | How the metrics are measured, when no dataset is on the input `validation`. |
| `tune` | mapping | | A hyperparameter search. |
| `metric` | string | `roc_auc` or `rmse` | The metric to optimize and to compare versions by. One of the [usual metrics](../models/train.md#metrics), or a function of the project as `MODULE:FUNCTION`. |
| `balance` | `weights`, `oversample`, or `smote` | | Gives rare classes more weight or more rows. For a classifier. |
| `weight` | string | | A column with the weight of each row. It's no feature. |
| `monotonic` | mapping | | Maps a numeric feature to `increasing` or `decreasing`. For estimators that are made of trees. |
| `calibrate` | `sigmoid` or `isotonic` | | Corrects the probabilities of a classifier. |
| `interval` | number between 0 and 1 | | Adds the range that holds the true value in this share of the cases. For a regression. |
| `seed` | integer | `0` | The random seed. |
| `learning_curve` | boolean | `false` | Also fits the model on parts of the rows, to see [whether more rows would help](../models/train.md#find-out-whether-more-rows-would-help). |

### prepare

Each entry of `prepare` names a feature and takes the following. See [Prepare features](../models/features.md).

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `kind` | `number`, `category`, `text`, or `date` | By the type of the column | What the values are. A column of numbers can be a `category`, and one of strings a `text`. |
| `missing` | `median`, `mean`, `most_frequent`, or `constant` | `median`, and for a category a value of its own | What a missing value becomes. A category takes only the last two, and a date all but `constant`. |
| `fill` | number or string | | The value for `missing: constant`. |
| `flag` | boolean | `false` | Adds a column that says whether the value was missing. For numbers and dates. |
| `encode` | `one_hot`, `ordinal`, `frequency`, `target`, or `native` | `one_hot` | How a category becomes a number. `native` is for LightGBM, XGBoost, and CatBoost. |
| `scale` | `standard`, `min_max`, `robust`, or `none` | `standard` for the algorithms that need it | The scale of numbers, of dates, and of categories with the encodings `ordinal`, `frequency`, and `target`. |
| `parts` | list | By the algorithm | What of a date becomes a number: any of `year`, `quarter`, `month`, `week`, `day`, `day_of_year`, `weekday`, `weekend`, `hour`, and `minute`. |
| `cycles` | list | By the algorithm | The parts of a date that become a sine and a cosine. All but `year` and `weekend`. |
| `words` | integer up to 1,000 | `100` | How many words of a text get a column. |

### validation and tune

The `validation` field takes exactly one of `holdout` and `folds`, and at most one of `by` and `order`:

| Field | Type | Description |
| --- | --- | --- |
| `holdout` | number between 0 and 1 | The share of rows to hold out. |
| `folds` | integer from 2 to 20 | The number of folds for cross-validation. |
| `by` | list | Key columns. Rows with the same key are either learned from or measured on. |
| `order` | string | A column with the time. The model is measured on later rows than it learned from. |

The columns in `by`, `order`, and `weight` are features only when you name them in `features`.

Give the `validation` field or a dataset on the input `validation`, not both.

The `tune` field takes the following. The rows that give the metrics of the version take no part in the search. See [Search for hyperparameters](../models/train.md#search-for-hyperparameters).

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `trials` | integer | `20` | The number of combinations to try. |
| `timeout` | duration | | Stops the search after this time. |
| `space` | mapping | The usual values for the estimator | Maps each parameter to the values that it can take. Required for an estimator that the form of the Studio doesn't offer. |

Each entry of `space` takes exactly one of `int: [LOW, HIGH]`, `float: [LOW, HIGH]`, or `choice: [VALUES]`. Add `log: true` to sample a range on a logarithmic scale.

A `train` transform runs only when it, or its model, is a build target, unless you set `rebuild: auto`.

## train_auto

Compares several algorithms and fits the best one. See [Compare algorithms](../models/train-auto.md).

```yaml
train_churn:
  type: train_auto
  inputs: {data: churn_train}
  outputs: {model: churn_model}
  target: churned
  exclude: [customer_id]
  preset: best
  algorithms: [lightgbm, random_forest, linear]
  tune: {trials: 40, timeout: 30m}
```

The ports are the ones of a [`train`](#train) transform. It takes the following fields, and all fields of a `train` transform except `estimator` and `params`:

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `task` | `classification` or `regression` | `classification` | What the model learns. It decides which algorithms are compared. |
| `preset` | `quick`, `interpretable`, or `best` | `quick` | Decides about the algorithms, the search, and the ensemble. |
| `algorithms` | list | The ones of the preset | Any of `linear`, `lasso`, `decision_tree`, `random_forest`, `extra_trees`, `lightgbm`, `xgboost`, `catboost`, `svm`, `knn`, `neural_net`, and `baseline`. |
| `ensemble` | `none`, `blend`, or `stack` | The one of the preset | Whether the best three also compete together. |
| `tune` | mapping | The one of the preset | `trials` for each algorithm, and a `timeout` for all of them together. It takes no `space`. |

A `train_auto` transform runs only when it, or its model, is a build target, unless you set `rebuild: auto`.

## train_python

Fits a model with a Python function of the project. See [Train with your own code](../models/train-python.md).

```yaml
train_churn:
  type: train_python
  inputs: {data: churn_train}
  outputs: {model: churn_model}
  target: churned
  exclude: [customer_id]
  function: steps.models:fit_churn
  params: {depth: 3}
```

The ports are the ones of a [`train`](#train) transform. It takes the following fields, and `target`, `features`, `exclude`, `validation`, `tune`, `metric`, `calibrate`, `interval`, `learning_curve`, and `seed` as described there. `tune` needs a `space`:

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `function` | string | | Required. The module path and the function name, as `MODULE:FUNCTION`. The function takes the features as a `pl.DataFrame` and the labels as a `pl.Series`, and returns a fitted `BaseEstimator`. |
| `task` | `classification` or `regression` | `classification` | What the function fits. It decides the metrics and how rows are held out. |
| `params` | mapping | | The keyword arguments of the function. A value can use `${params.NAME}` and `${run.date}`. |

A `train_python` transform runs only when it, or its model, is a build target, unless you set `rebuild: auto`.

## train_clusters

Finds groups of similar rows. See [Find clusters](../models/clusters.md).

```yaml
find_kinds:
  type: train_clusters
  inputs: {data: trip_shapes}
  outputs: {model: trip_kinds_model}
  exclude: [trip_id]
  algorithm: kmeans
  clusters: [3, 8]
  names: {1: Evening commute, 2: Morning commute}
```

| Port | Kind | Description |
| --- | --- | --- |
| Input `data` | Table | Required. The rows to divide. |
| Output `model` | Model | The fitted model. Each build is a version. |

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `algorithm` | `kmeans`, `gaussian_mixture`, or `bayesian_mixture` | `kmeans` | How groups are found. |
| `clusters` | integer from 2 to 50, or a list of two | `[2, 10]` | The number of clusters, or the smallest and the largest number to try. The one with the best silhouette is kept. A `bayesian_mixture` finds the number by itself, up to the largest one. |
| `names` | mapping | | Maps the number of a cluster to its name. The largest cluster is 1. |
| `features` | list | | The columns that count. Empty means every column. |
| `exclude` | list | | Columns to leave out. Not together with `features`. |
| `prepare` | mapping | | Maps a column to how it becomes a number, as for [`train`](#prepare). The encodings `target` and `native` aren't available. |
| `params` | mapping | | Arguments for `KMeans`, `GaussianMixture`, or `BayesianGaussianMixture` of scikit-learn. |
| `seed` | integer | `0` | The random seed. |

The metrics of a version are `silhouette` and `clusters`.

A `train_clusters` transform runs only when it, or its model, is a build target, unless you set `rebuild: auto`.

## train_anomalies

Learns what is usual with an isolation forest. See [Find anomalies](../models/anomalies.md).

```yaml
learn_usual:
  type: train_anomalies
  inputs: {data: trip_shapes}
  outputs: {model: odd_trips_model}
  exclude: [trip_id]
  share: 0.005
  params: {n_estimators: 200}
```

The ports are the ones of a [`train_clusters`](#train_clusters) transform. It takes the following fields, and `features`, `exclude`, `prepare`, and `seed` as described there:

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `share` | number above 0, up to 0.5 | `0.01` | Which share of the rows is expected to be unusual. So many of them are marked. |
| `params` | mapping | | Arguments for `IsolationForest` of scikit-learn. |

The metrics of a version are `anomalies`, the number of marked rows, and `share`.

A `train_anomalies` transform runs only when it, or its model, is a build target, unless you set `rebuild: auto`.

## train_forecast

Learns how one or many series go on. See [Forecast series over time](../models/forecast.md).

```yaml
learn_stations:
  type: train_forecast
  inputs: {data: station_days}
  outputs: {model: station_outlook_model}
  target: trips
  time: day
  series: [station_id]
  horizon: 7
  known: [temperature, rain_mm]
  holidays: [DE]
```

| Port | Kind | Description |
| --- | --- | --- |
| Input `data` | Table | Required. One row for each series and step. Rows after the last value of the target are steps to come. |
| Output `model` | Model | The fitted model. Each build is a version. |

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `target` | string | | Required. The column with the number to forecast. |
| `time` | string | | Required. The column with the date or the time. |
| `series` | list | | The columns that tell the series apart. Empty means a single series. |
| `horizon` | integer | | Required. How many steps to look ahead. |
| `every` | `minute`, `5_minutes`, `15_minutes`, `30_minutes`, `hour`, `day`, `week`, `month`, `quarter`, or `year` | From the rows | How long a step is. |
| `gap` | integer | `0` | How many steps between the last known value and the first forecast are left out. |
| `known` | list | | The columns whose values are known for the steps to come. |
| `observed` | list | | The columns that are only known up to the last value. |
| `holidays` | list | | Countries whose holidays count, such as `DE`, or `DE-BY` for a part of one. |
| `aggregate` | `sum`, `mean`, `min`, `max`, or `last` | | How several rows of a step become one. Without it, they are an error. Of the other columns, numbers become their mean, and anything else the first value. |
| `missing` | `linear`, `last`, `zero`, or `empty` | `linear` | What a step without a value gets. |
| `season` | integer | From the step | After how many steps values are alike, such as 7 for days. `1` means that there is no season. |
| `lags` | list of integers | From the season | Which of the last values the algorithms see that learn from all series. `1` is the last one. |
| `windows` | list of integers | From the season | Over how many of the last steps they see the mean and the spread. |
| `preset` | `quick`, `statistical`, or `best` | `quick` | What is compared, and how long it is searched. |
| `algorithms` | list | From the preset | `naive`, `seasonal_naive`, `croston`, `ets`, `arima`, `theta`, `linear`, `random_forest`, `extra_trees`, `lightgbm`, `xgboost`, `catboost`, and `neural_net`. |
| `blend` | boolean | From the preset | Whether the average of the best three competes, too. |
| `tune` | mapping | | A search for parameters, with `trials` and `timeout` as for [`train`](#validation-and-tune). Each algorithm has a space of its own. |
| `backtests` | integer from 1 to 20 | Up to `3` | How many times in the past are forecast. |
| `metric` | string | `mase` | `mase`, `wape`, `smape`, `rmse`, `mae`, `mape`, or a function of the project. |
| `interval` | number between 0 and 1, or `null` | `0.9` | The share of the cases that the range around a forecast holds. |
| `seed` | integer | `0` | The random seed. |

A `train_forecast` transform runs only when it, or its model, is a build target, unless you set `rebuild: auto`.

## predict

Scores rows with a model. Keeps the columns of the input and adds the prediction. See [Evaluate and score](../models/evaluate-and-score.md#score-rows).

```yaml
score_customers:
  type: predict
  inputs: {model: churn_model, data: features_binned}
  outputs: {data: churn_scores}
```

| Port | Kind | Description |
| --- | --- | --- |
| Input `model` | Model | Required. The model to use. |
| Input `data` | Table | Required. The rows to score. |
| Output `data` | Table | The rows with the prediction. |

| Field | Type | Description |
| --- | --- | --- |
| `threshold` | number between 0 and 1, or a variable | The probability from which on the second of two classes is predicted. Without it, the estimator decides, usually at 0.5. |
| `reasons` | integer from 1 to 20 | Adds the column `reasons` with this many features that moved the prediction the most. See [Add the reasons of each prediction](../models/evaluate-and-score.md#add-the-reasons-of-each-prediction). |
| `overrides` | list | Rules that replace a prediction. Adds the column `override`. |

Each entry of `overrides` takes the following fields. The first rule that is true for a row counts.

| Field | Type | Description |
| --- | --- | --- |
| `when` | expression | Required. The rows that the rule is for. It can use the columns of the input, `prediction`, and `probability`. |
| `prediction` | value | Required. What is predicted instead. For a classifier, one of its classes. |
| `name` | string | What the column `override` says. Without it, the column holds the expression. |

## forecast

Gives the next steps of each series after its last value. See [Forecast the next steps](../models/forecast.md#forecast-the-next-steps).

```yaml
forecast_stations:
  type: forecast
  inputs: {model: station_outlook_model, data: station_days, future: days_ahead}
  outputs: {data: station_outlook}
```

| Port | Kind | Description |
| --- | --- | --- |
| Input `model` | Model | Required. The output of a [`train_forecast`](#train_forecast) transform. |
| Input `data` | Table | Required. The past of the series, with the columns that the model learned from. |
| Input `future` | Table | The columns in `known` for the steps to come. Without a column for the series, its rows count for all of them. |
| Output `data` | Table | A row for each series and step, with `prediction`, and with a range also `prediction_low` and `prediction_high`. |

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `horizon` | integer | That of the model | How many steps to look ahead. |
| `history` | boolean | `false` | Also keeps the steps before, with their true values. |

## evaluate

Measures a model on labeled rows. See [Evaluate and score](../models/evaluate-and-score.md#evaluate-a-model).

```yaml
evaluate_churn:
  type: evaluate
  inputs: {model: churn_model, data: churn_test}
  outputs: {evaluation: evaluation}
```

| Port | Kind | Description |
| --- | --- | --- |
| Input `model` | Model | Required. The model to measure. |
| Input `data` | Table | Required. Rows with the true label. |
| Output `evaluation` | Evaluation | The metrics, as a table with the columns `metric` and `value`, and the plots of the model page. |

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `metrics` | list | | Functions of the project that measure the model as well, each as `MODULE:FUNCTION`. |
| `threshold` | number between 0 and 1, or a variable | | The probability from which on the second of two classes is predicted. Use the same one in the `predict` transform. |
| `profit` | mapping | | What right and wrong predictions are worth. Adds the metric `profit`, the average per row. |
| `groups` | list | | Columns whose values get metrics of their own. |
| `fairness` | mapping | | Compares how groups of rows are treated. Adds a metric `parity_COLUMN` for each column. |
| `explain` | boolean | `true` | Whether to compute the [explanations](../models/explain.md), which take thousands of predictions. |
| `recorded` | boolean | `false` | Measures the predictions that stand in the rows already, and doesn't ask the model again. The input needs the columns that a [`predict` transform](#predict) adds. See [Join the truth that comes later](../models/monitor.md#join-the-truth-that-comes-later). |

`threshold` and `profit` need a classifier with two classes. The `profit` field takes at least one of the following. A cost is a negative number, and a field that you leave out is 0.

| Field | Description |
| --- | --- |
| `true_positive` | The value of a row that is predicted as the second class and is one. |
| `false_positive` | The value of a row that is predicted as the second class and isn't one. |
| `false_negative` | The value of a row that is of the second class and isn't predicted as one. |
| `true_negative` | The value of a row that isn't of the second class and isn't predicted as one. |

The `fairness` field takes the following:

| Field | Type | Description |
| --- | --- | --- |
| `columns` | list | Required. The columns whose groups are compared. They don't have to be features. |
| `outcome` | value | The class that is good to get. The default is the second of two classes. Required when the model has more. |

## sync

Copies a table unchanged. Use it to give a dataset another place, such as a file in a connection.

```yaml
datasets:
  features_export:
    connection: warehouse
    path: exports/features.parquet

transforms:
  export_features:
    type: sync
    inputs: {data: features}
    outputs: {data: features_export}
```

| Port | Kind | Description |
| --- | --- | --- |
| Input `data` | Table | Required. The dataset to copy. |
| Output `data` | Table | The same rows. |

A `sync` transform has no fields of its own.

## Related pages

- See the [dataset reference](datasets.md) for what a transform reads and writes.
- See the [op reference](ops.md) for the ops of a `query` transform.
- See [Flows and nodes](../concepts/flows-and-nodes.md) for how datasets and transforms form a flow.
