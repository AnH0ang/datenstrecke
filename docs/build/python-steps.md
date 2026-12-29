---
title: "Write a Python transform"
description: "Transform data with your own Python function, written in the Studio or in a file of the project. Its arguments are the input ports, and its results are the output ports."
---

When a transformation needs code, use a `python` transform. It runs one Python function on the datasets that it reads.
The function needs no decorator and no base class. Its type hints tell datenstrecke what the inputs, the outputs, and the settings are.

The function lives in one of two places:

- **In the transform itself.** You write it in the Studio, and it's saved in the flow. Start with this one.
- **In a Python file of the project.** Several transforms, notebooks, and tests can use it. See [Run a function of the project](#run-a-function-of-the-project).

## Write the code in the Studio

1. On the canvas, select the dataset that the code reads.
1. On the toolbar, click **Add**, and then choose **python** under **Steps and code**.

    The inspector opens with a function that takes the dataset and returns it unchanged.

1. Change the code. To see more of it, click **Full editor**, or double-click the transform.
1. In the full editor, click **Run** or press <kbd>Cmd+Enter</kbd> to see the first rows of the result. A run reads a sample of the inputs and writes nothing.
1. Click **Done**, and then [save your edits](edit-flows.md#save-your-edits).

To change the code later, click the transform on the canvas.

![The full editor of a python transform: the columns of its input on the left, the code, and the rows of the last run below it](../images/python-editor.png)

The arguments of the function and the inputs of the transform stay in step:

- **Connect another dataset** to the transform on the canvas, or click **Add an input** in the full editor. The function gets one more argument.
- **Add an argument** with a type hint to the function. The transform gets one more input, and you choose the dataset for it.
- **Rename an argument.** The dataset stays connected to it.

The Studio checks the code while you type and names the line of an error. For a function that only takes and returns `pl.LazyFrame`, the check calls it with empty tables, so it also finds a column that doesn't exist.

Writing code takes the scope `code:write`, which the role `analyst` doesn't have. See [Scopes](../reference/scopes.md).

## Follow the rules of the signature

In the flow, the code stands in the field `code`:

```yaml title="flows/features.yaml"
transforms:
  bin_recency:
    type: python
    inputs: {features: features}
    outputs: {data: features_binned}
    code: |
      import polars as pl


      def bin_recency(features: pl.LazyFrame) -> pl.LazyFrame:
          bucket = pl.col("days_since_seen").cut([7, 30, 90]).cast(pl.String)
          return features.with_columns(bucket.alias("recency_bucket"))
```

The transform runs the last function in the code that has type hints. Write helper functions above it. The code can import the packages and the modules of the project.

The signature follows these rules:

- **Inputs are positional arguments with a type hint.** The hint decides what the function receives. Each argument is an input port of the transform.
- **Settings are keyword-only arguments**, which come after the `*`. An argument without a default is required. The field `params` of the transform sets them.
- **The return type is required.** It decides what the transform writes.

| Type hint | As an input | As a return type |
| --- | --- | --- |
| `pl.LazyFrame` | A lazy scan of the table. Your code reads only the rows and columns that it uses. | A table |
| `pl.DataFrame` | The table, collected into memory. | A table |
| `datenstrecke.Model` | The current version of a model. | A model |

Prefer `pl.LazyFrame` for both. The rows of a function that only transforms a lazy frame never have to fit into memory as a whole, and the check can derive the schema of the result without reading data.

The function runs in a Python process with the [Python environment](../concepts/projects.md#the-python-environment) of the project. The process may have run other steps before, but your modules are imported again for each one, so don't keep anything in a global variable for the next step. The engine hands the rows over as files, so a function doesn't read from the store or from a connection itself.

## Run a function of the project

To use a function in several transforms, or to edit and test it on your machine, put it in a Python file of the project, by convention in the `steps/` folder:

```python title="steps/features.py"
import polars as pl


def bin_recency(features: pl.LazyFrame, *, edges: list[int]) -> pl.LazyFrame:
    """Bucket days since the customer was last seen."""
    return features.with_columns(
        pl.col("days_since_seen").cut(edges).cast(pl.String).alias("recency_bucket")
    )
```

Then name it as `module:function` in the field `function`, in the place of `code`:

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

In the Studio, open the **Form** tab of the transform, click **Use a function of the project instead**, and choose the function. The list holds every function of the project that has type hints.

The following sections show functions in files. They work the same way in the field `code`.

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

- **The code changes.** The fingerprint covers the field `code`, or the module of the function, and every project module that either one imports. A change to a comment or to formatting doesn't count.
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
