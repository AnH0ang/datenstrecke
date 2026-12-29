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
The rows are downloaded to a temporary folder as a Parquet file, once for each snapshot, and Polars scans the file.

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
| `name` | The name of a dataset that holds a model: the `model` output of a `train`, `train_auto`, or `train_python` transform, or of a `python` transform whose function returns a model. |

## Which environment is read

`dataset` and `model` read one environment:

- **In a notebook session in the Studio**, they read the environment of the branch that the session was started on.
- **On your machine**, they look for a project folder around the current folder and read its local `dev` environment. They start the engine for this with [`datenstrecke serve`](cli.md#serve), and it ends with your script.
- **On your machine with the address of a server**, they read from that server.

The following environment variables decide which one it is. A notebook session has them already:

| Variable | Description |
| --- | --- |
| `DATENSTRECKE_ENV` | The environment, such as `prod` or the name of a branch. The default is `dev`. |
| `DATENSTRECKE_URL` | The address of a server. Without it, the local project is read. |
| `DATENSTRECKE_TOKEN` | A [token](../manage/tokens.md) for the project on the server. |
| `DATENSTRECKE_PROJECT` | The key of the project. Without it, it's the project of the token. |

```bash
export DATENSTRECKE_URL=https://datenstrecke.example.com
export DATENSTRECKE_TOKEN=dst_...
export DATENSTRECKE_ENV=prod
```

To read a dataset from a server, the token needs the scopes `project:read` and `dataset:export`. For a model, it also needs `model:read`.

!!! note

    `ds.model` loads the model from the MLflow of the installation, at the address that the server itself uses. Outside of the installation, this address usually can't be reached, so use `ds.model` in a notebook session or with a local project.

## Model

A fitted estimator with what is needed to use it.
`ds.model` returns one, a function of a `python` transform can receive one as an input, and it can return one.

| Attribute | Type | Description |
| --- | --- | --- |
| `estimator` | Any | The fitted scikit-learn compatible estimator. For a model of a `train` or `train_auto` transform, a pipeline that includes the preparation of the features. For a `train_python` transform, what the function returned. |
| `features` | `list[str]` | The feature columns. |
| `target` | `str` | The label column. |
| `metrics` | `dict[str, float]` | The metrics of the version. |
| `params` | `dict` | The arguments that the estimator was built with. |
| `task` | `str` | `classification` or `regression`. |
| `classes` | `list` | The classes of a classifier. |

### predict

```python
model.predict(frame: polars.DataFrame, threshold: float | None = None) -> polars.DataFrame
```

Returns the frame with a `prediction` column. For a classifier with two classes, it also adds `probability`. For more classes, it adds one `probability_CLASS` column per class. For a regression with an [`interval`](../models/train.md#add-a-range-to-each-prediction), it adds `prediction_low` and `prediction_high`.
The frame must hold every feature column. With `threshold`, a classifier with two classes predicts the second one from this probability on.

### measure

```python
model.measure(frame: polars.DataFrame) -> dict[str, float]
```

Returns the [usual metrics](../models/train.md#metrics) of the model on rows with a label. Rows without a label are left out.

### Create a model in a function

```python
from datenstrecke import Model

Model(estimator=fitted, features=["n_events", "spend"], target="churned")
```

See [Train a model in a function](../build/python-steps.md#train-a-model-in-a-function).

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
| `distinct(frame, column, most=500)` | The different values of a column, sorted, as a `pl.Series`. Raises an error when there are more than `most`. |
| `join_area(frame, other, *, at, area, how="left", suffix="_right")` | Joins each place to the areas it lies in. |
| `join_fuzzy(frame, other, *, on, to, by=(), threshold=0.5, keep="best", how="left", into="similarity", suffix="_right")` | Joins texts that are written alike. |
| `join_near(frame, other, *, at, to, within=None, unit="km", keep="nearest", how="left", into="distance", suffix="_right")` | Joins places by their distance. |
| `sample(frame, *, rows=None, fraction=None, by=(), seed=0)` | Draws the same random rows each time. |
| `unpack(frame, column, fields=None, prefix="")` | Turns the fields of JSON objects into columns. |

The others take and return an expression:

| Function | Description |
| --- | --- |
| `distance(latitude, longitude, to_latitude, to_longitude, unit="km")` | The distance of two places. Each argument is an expression or a number. |
| `hash_text(column, salt="")` | The SHA-256 hash of the salt followed by the value. |
| `mask_text(column, first=0, last=0, character="*")` | Hides the characters of a text. |

## Related pages

- See [Write a Python transform](../build/python-steps.md) for the signature of a function.
- See [Explore data in a notebook](../build/notebooks.md) to use `dataset` and `model` interactively.
