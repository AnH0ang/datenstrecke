---
title: "Write a Python step"
description: "Call your own Python function from a flow. Type hints define the inputs, the outputs, and the settings of the step."
---

When a transformation needs code, write it as a plain Python function and call it from a `python` node.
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

- **Inputs are positional arguments with a type hint.** The hint decides what the function receives.
- **Settings are keyword-only arguments**, which come after the `*`. An argument without a default is required.
- **The return type is required.** It decides what the node gives.

| Type hint | As an input | As a return type |
| --- | --- | --- |
| `pl.LazyFrame` | A lazy plan of the upstream dataset. Nothing is read until your code collects it. | A dataset |
| `pl.DataFrame` | The upstream dataset, collected into memory. | A dataset |
| `datenstrecke.Model` | The current version of an upstream model. | A model |

Prefer `pl.LazyFrame` for both. A step that only transforms a lazy plan stays part of the plan of the nodes that read it, and the check can derive its schema without reading data.

## Call the function from a flow

Add a `python` node that names the function as `module:function`:

```yaml title="flows/features.yaml"
features_binned:
  type: python
  function: steps.features:bin_recency
  inputs: {features: features}
  params: {edges: [7, 30, 90]}
```

| Field | Description |
| --- | --- |
| `function` | The module path and the function name, separated by a colon. |
| `inputs` | Maps each input argument of the function to a node. |
| `params` | The keyword arguments of the function. A value can use `${params.NAME}` and `${run.date}`. |

In the Studio, add a **python** node and choose the function in the form. The form lists every function of the project that has type hints, and builds the fields for its settings from the signature.

## Return several outputs

To return more than one dataset, declare a `TypedDict` as the return type.
Each key becomes an output of the node:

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

Other nodes read the outputs as `NODE.valid` and `NODE.rejected`, where `NODE` is the name of the `python` node.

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
| `logger` | A logger. Its messages appear in the log of the node on the run page. |
| `scratch` | A temporary folder for files that the step needs while it runs. |

Use `ctx.run_date` instead of the clock. A step that calls `date.today()` gives a different result on each run, and the engine can't know that it should rebuild.

## When a python node rebuilds

A `python` node is stale when its definition or its inputs change, like every node. It's also stale in the following cases:

- **The code changes.** The fingerprint covers the module of the function and every project module that it imports. A change to a comment or to formatting doesn't count.
- **The dependencies change.** The fingerprint covers the lockfile of the project.

## Train a model in a step

A step can return a `datenstrecke.Model` when the `train` node doesn't fit your case.
Wrap a fitted scikit-learn compatible estimator with the features and the target that it expects. The first input of the step must hold these columns:

```python
import polars as pl
from datenstrecke import Model
from sklearn.linear_model import LogisticRegression


def fit(train: pl.DataFrame) -> Model:
    features = ["n_events", "spend", "tenure_days"]
    estimator = LogisticRegression().fit(train.select(features), train["churned"])
    return Model(estimator=estimator, features=features, target="churned")
```

datenstrecke logs and versions such a model like the model of a `train` node.

## Related pages

- See the [Python API reference](../reference/python-api.md) for `Context`, `Model`, `dataset`, and `model`.
- See [Projects](../concepts/projects.md#the-python-environment) to add a package to the environment of the project.
- See [Test a flow](flow-tests.md) to test a step on a few rows.
