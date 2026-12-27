---
title: "Write a Python transform"
description: "Run your own Python function in a flow. Its arguments are the input ports, its results are the output ports, and its type hints say what each one is."
---

When a transformation needs code, write it as a plain Python function and run it with a `python` transform.
The function needs no decorator and no base class. Its type hints tell datenstrecke what the inputs, the outputs, and the settings are.

## Write the function

Put the function in a Python file of the project, by convention in the `steps/` folder:

```python title="steps/features.py"
import polars as pl


def bin_recency(features: pl.LazyFrame, *, edges: list[int]) -> pl.LazyFrame:
    """Bucket days since the customer was last seen."""
    return features.with_columns(
        pl.col("days_since_seen").cut(edges).cast(pl.String).alias("recency_bucket")
    )
```

The signature follows these rules:

- **Inputs are positional arguments with a type hint.** The hint decides what the function receives. Each argument is an input port of the transform.
- **Settings are keyword-only arguments**, which come after the `*`. An argument without a default is required.
- **The return type is required.** It decides what the transform writes.

| Type hint | As an input | As a return type |
| --- | --- | --- |
| `pl.LazyFrame` | A lazy plan of the table. Nothing is read until your code collects it. | A table |
| `pl.DataFrame` | The table, collected into memory. | A table |
| `datenstrecke.Model` | The current version of a model. | A model |

Prefer `pl.LazyFrame` for both. A function that only transforms a lazy plan stays part of the plan of the transforms that read its result, and the check can derive the schema without reading data.

## Run the function in a flow

Add a `python` transform that names the function as `module:function`:

```yaml title="flows/features.yaml"
transforms:
  bin_recency:
    type: python
    inputs: {features: features}
    outputs: {data: features_binned}
    function: steps.features:bin_recency
    params: {edges: [7, 30, 90]}
```

| Field | Description |
| --- | --- |
| `function` | The module path and the function name, separated by a colon. |
| `inputs` | Maps each input argument of the function to a dataset. The port is the name of the argument. |
| `outputs` | Maps each result of the function to a dataset. A function that returns one frame has the port `data`. A function that returns one model has the port `model`. |
| `params` | The keyword arguments of the function. A value can use `${params.NAME}` and `${run.date}`. |

In the example, the argument `features` reads the dataset `features`, and the frame that the function returns becomes the dataset `features_binned`.

In the Studio, add a **python** transform and choose the function in the form. The form lists every function of the project that has type hints, and builds the ports and the fields for the settings from the signature.

## Return several outputs

To return more than one result, declare a `TypedDict` as the return type.
Each field becomes an output port of the transform:

```python title="steps/quality.py"
from typing import TypedDict

import polars as pl


class Parts(TypedDict):
    valid: pl.LazyFrame
    rejected: pl.LazyFrame


def separate(orders: pl.LazyFrame) -> Parts:
    ok = pl.col("amount") >= 0
    return {"valid": orders.filter(ok), "rejected": orders.filter(~ok)}
```

The transform gives each port a dataset:

```yaml
separate_orders:
  type: python
  inputs: {orders: orders}
  outputs: {valid: orders_valid, rejected: orders_rejected}
  function: steps.quality:separate
```

Other transforms read `orders_valid` and `orders_rejected` like any other dataset.

## Read the context of the run

To read the date of the run, the environment, or the parameters of the project, add an argument with the type `datenstrecke.Context`:

```python
from datetime import timedelta

import polars as pl
from datenstrecke import Context


def recent(events: pl.LazyFrame, ctx: Context, *, days: int = 30) -> pl.LazyFrame:
    first = ctx.run_date - timedelta(days=days)
    ctx.logger.info("Keeping events since %s", first)
    return events.filter(pl.col("ts").dt.date() >= first)
```

| Attribute | Holds |
| --- | --- |
| `run_date` | The logical date of the run, as a `datetime.date`. |
| `environment` | The name of the environment, such as `prod`. |
| `params` | The parameters of the project with their values for this run. |
| `logger` | A logger. Its messages appear in the log of the transform on the run page. |
| `scratch` | A temporary folder for files that the function needs while it runs. |

Use `ctx.run_date` instead of the clock. A function that calls `date.today()` gives a different result on each run, and the engine can't know that it should rebuild.

## When a python transform runs again

A `python` transform is stale when its definition or one of its inputs changes, like every transform. It's also stale in the following cases:

- **The code changes.** The fingerprint covers the module of the function and every project module that it imports. A change to a comment or to formatting doesn't count.
- **The dependencies change.** The fingerprint covers the lockfile of the project.

## Use a model in a function

A function reads a model through an argument with the type `datenstrecke.Model`. The argument is an input port that takes a model:

```python title="steps/scores.py"
import polars as pl
from datenstrecke import Model


def top_risks(model: Model, customers: pl.DataFrame, *, share: float = 0.1) -> pl.DataFrame:
    scored = model.predict(customers)
    return scored.sort("probability", descending=True).head(int(scored.height * share))
```

```yaml
pick_top_risks:
  type: python
  inputs: {model: churn_model, customers: features_binned}
  outputs: {data: top_risks}
  function: steps.scores:top_risks
```

## Train a model in a function

To fit a model with your own code and have it measured, use a [`train_python` transform](../models/train-python.md).

A function of a `python` transform can return a `datenstrecke.Model` when that doesn't fit your case either, such as when it reads several tables or measures the model itself.
Wrap a fitted scikit-learn compatible estimator with the features and the target that it expects. The first table in `inputs` must hold these columns:

```python title="steps/models.py"
import polars as pl
from datenstrecke import Model
from sklearn.linear_model import LogisticRegression


def fit(train: pl.DataFrame) -> Model:
    features = ["n_events", "spend", "tenure_days"]
    estimator = LogisticRegression().fit(train.select(features), train["churned"])
    return Model(estimator=estimator, features=features, target="churned")
```

The result of such a function has the port `model`:

```yaml
fit_simple:
  type: python
  inputs: {train: churn_train}
  outputs: {model: simple_model}
  function: steps.models:fit
```

datenstrecke logs and versions such a model like the model of a `train` transform. It doesn't measure it: the version has the metrics that the function passes to `Model` as `metrics`.

## Related pages

- See the [Python API reference](../reference/python-api.md) for `Context`, `Model`, `dataset`, and `model`.
- See [Projects](../concepts/projects.md#the-python-environment) to add a package to the environment of the project.
- See [Test a flow](flow-tests.md) to test a function on a few rows.
