---
title: "Python API"
description: "What Python functions and notebooks import from the datenstrecke package: dataset, model, Model, Context, Loss, and functions on tables."
---

The `datenstrecke` package has a small surface for the code of a project.
Notebooks and scripts use it to read snapshots and models. The functions of `python` transforms use it for type hints.

```python
import datenstrecke as ds
```

## dataset

```python
ds.dataset(name: str) -> polars.LazyFrame
```

Returns the current snapshot of a dataset as a lazy frame.

| Parameter | Description |
| --- | --- |
| `name` | The name of a dataset that holds a table. |

```python
features = ds.dataset("features")
test = ds.dataset("churn_test").collect()
```

The function raises an error if the dataset has no snapshot in the environment. Build it first.
A dataset that is read from files keeps no snapshot unless you set `stored: true` on it.

## model

```python
ds.model(name: str) -> datenstrecke.Model
```

Returns the current version of a model.

| Parameter | Description |
| --- | --- |
| `name` | The name of a dataset that holds a model: the `model` output of a transform that trains one, such as `train`, or of a `python` transform whose function returns a model. |

## Which environment is read

`dataset` and `model` read one environment:

- In a notebook session in the Studio, they read the environment of the branch that the session was started on.
- Anywhere else, they look for a project folder around the current folder and read its local `dev` environment. To read another one, set the `DATENSTRECKE_ENV` environment variable.

## Model

A fitted estimator with what is needed to use it.
`ds.model` returns one, a function of a `python` transform can receive one as an input, and it can return one.

| Attribute | Type | Description |
| --- | --- | --- |
| `estimator` | Any | The fitted scikit-learn compatible estimator. For a model of any other transform than `train_python`, a pipeline that includes the preparation of the features. For a `train_python` transform, what the function returned. |
| `features` | `list[str]` | The feature columns. |
| `target` | `str` | The label column. Empty for a model that learned without one. |
| `metrics` | `dict[str, float]` | The metrics of the version. |
| `params` | `dict` | The arguments that the estimator was built with. |
| `task` | `str` | `classification`, `regression`, `clustering`, `anomalies`, or `forecasting`. |
| `classes` | `list` | The classes of a classifier, or the names of the clusters. |
| `names` | `list[str]` | What the clusters of a clustering are called, in the order of their numbers. Empty means `Cluster 1`, `Cluster 2`, and so on. |

### predict

```python
model.predict(frame: polars.DataFrame, threshold: float | None = None) -> polars.DataFrame
```

Returns the frame with a `prediction` column. For a classifier with two classes, it also adds `probability`. For more classes, it adds one `probability_CLASS` column per class. For a regression with an [`interval`](../models/train.md#add-a-range-to-each-prediction), it adds `prediction_low` and `prediction_high`. For [clusters](../models/clusters.md#what-a-prediction-adds), `prediction` is the name of the cluster, and for [anomalies](../models/anomalies.md#what-a-prediction-adds), it says whether the row is one, beside its `score`.
The frame must hold every feature column. With `threshold`, a classifier with two classes predicts the second one from this probability on.

### forecast

```python
model.forecast(
    rows: polars.DataFrame,
    future: polars.DataFrame | None = None,
    *,
    horizon: int | None = None,
    history: bool = False,
) -> polars.DataFrame
```

Returns the next steps of each series in `rows`, for a model of a [`train_forecast`](../models/forecast.md) transform. `future` holds what is known in advance about these steps. The other arguments are the fields of a [`forecast`](transforms.md#forecast) transform. Any other model raises an error.

### measure

```python
model.measure(frame: polars.DataFrame) -> dict[str, float]
```

Returns the [usual metrics](../models/train.md#metrics) of the model on rows with a label. Rows without a label are left out. A model without a target has none, so that's an error.

### Create a model in a function

```python
from datenstrecke import Model

Model(estimator=fitted, features=["n_events", "spend"], target="churned")
```

An estimator that finds clusters or anomalies has no `target`, so leave it out. To call the clusters something, give `names`.

See [Train a model in a function](../build/python-steps.mdx#train-a-model-in-a-function).

## Context

The type hint for the context of a run. A function of a `python` transform that has an argument of this type receives the context.

```python
from datenstrecke import Context


def recent(events: pl.LazyFrame, ctx: Context) -> pl.LazyFrame: ...
```

| Attribute | Type | Description |
| --- | --- | --- |
| `run_date` | `datetime.date` | The logical date of the run. |
| `environment` | `str` | The environment, such as `prod`. |
| `params` | `dict` | The parameters of the project with their values for this run. |
| `logger` | `logging.Logger` | A logger for the log of the transform. |
| `scratch` | `pathlib.Path` | A temporary folder. |

## Loss

The return type of a [metric of your own](../models/train.md#use-a-metric-of-your-own) of which less is better. It's another name for `float`.

```python
from datenstrecke import Loss


def missed(rows: pl.DataFrame) -> Loss: ...
```

## Functions on tables

These functions do what the [ops](ops.md) of the same names do, for a step or a notebook. The code that the Studio exports uses them too.

A function whose first argument is a lazy frame works with `pipe`:

```python
import datenstrecke as ds
import polars as pl


def locate(reports: pl.LazyFrame, stations: pl.LazyFrame) -> pl.LazyFrame:
    return reports.pipe(ds.join_near, stations, at=["lat", "lon"], to=["lat", "lon"], within=2)
```

| Function | Description |
| --- | --- |
| `across(frame, columns, expression, name="{column}")` | Computes one SQL expression for each of several columns. |
| `compare_rows(frame, other, keep="both")` | The rows that another table has too, or with `keep="only_here"` the ones that it lacks. |
| `distinct(frame, column, most=500)` | The different values of a column, sorted, as a `pl.Series`. Raises an error when there are more than `most`. |
| `fill_typical(frame, columns, value, *, by=(), suffix="")` | Fills nulls with the `"median"` or the `"mode"`, the most frequent value. |
| `join_area(frame, other, *, at, area, how="left", suffix="_right")` | Joins each place to the areas it lies in. |
| `join_fuzzy(frame, other, *, on, to, by=(), threshold=0.5, keep="best", how="left", into="similarity", suffix="_right")` | Joins texts that are written alike. |
| `join_near(frame, other, *, at, to, within=None, unit="km", keep="nearest", how="left", into="distance", suffix="_right")` | Joins places by their distance. |
| `join_where(frame, other, *, where, left_on=(), right_on=(), how="inner", suffix="_right")` | Joins rows that meet [more conditions](ops.md#join-on-other-conditions) than equal keys. Each condition is a dictionary with the fields of the op. `how` is `inner`, `left`, `semi`, `anti`, or `anti_other` for the rows of `other` without a match. |
| `resample(frame, column, *, every, values, by=())` | One row for each step of time, without gaps. `values` maps each column to a dictionary with `aggregate` and `fill`. |
| `sample(frame, *, rows=None, fraction=None, by=(), seed=0)` | Draws the same random rows each time. |
| `unpack(frame, column, fields=None, prefix="")` | Turns the fields of JSON objects into columns. |
| `with_sql(frame, columns)` | Adds or replaces columns, as the op `with_columns` does. `columns` maps each name to its SQL expression. |

The others take and return an expression:

| Function | Description |
| --- | --- |
| `date_shift(date, by, unit="day")` | A date moved by a number of days, working days, weeks, months, quarters, or years. |
| `distance(latitude, longitude, to_latitude, to_longitude, unit="km")` | The distance of two places. Each argument is an expression or a number. |
| `hash_text(column, salt="")` | The SHA-256 hash of the salt followed by the value. |
| `mask_text(column, first=0, last=0, character="*")` | Hides the characters of a text. |
| `url_param(url, name)` | The value of one parameter of a web address, decoded. |
| `url_part(url, part)` | One part of a web address: `scheme`, `host`, `port`, `path`, `query`, or `fragment`. |
| `working_days(start, end)` | The number of days from Monday to Friday between two dates. |

## Related pages

- See [Write a Python transform](../build/python-steps.mdx) for the signature of a function.
- See [Explore data in a notebook](../build/notebooks.md) to use `dataset` and `model` interactively.
