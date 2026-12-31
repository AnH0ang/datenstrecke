---
title: "Use parameters"
description: "Give a value a name, use it in expressions and paths, and set it differently for prod, for branches, or for one build."
---

A parameter gives one value a name, such as the first day of a training window.
You define it once in the manifest and use it in expressions, paths, and the arguments of Python functions as `${params.NAME}`.
A transform runs again only when the value of a parameter that it uses changes.

## Define a parameter in the Studio

1. Go to **Settings** > **Parameters**.
1. Click **Add parameter**.
1. Enter a name, choose a type, and enter a default.
1. Optional: Enter a value for `prod` or for branches. An empty field uses the default.
1. Click **Save to the branch**.

![The Parameters settings page with the parameter train_start of the type date, its default, and a different value for branches](../images/parameters.png)

The Studio stores the parameter in the manifest as a commit on your branch. `prod` sees the change after you publish the branch.

## Define a parameter in the manifest

Parameters live under `params` in `datenstrecke.yaml`. The `environments` field overrides values for `prod` or for `dev`, where `dev` stands for every branch:

```yaml title="datenstrecke.yaml"
params:
  train_start:
    type: date
    default: 2025-01-01
    description: First day of the training window.

environments:
  dev:
    params:
      train_start: 2026-01-01     # A shorter window while developing
```

A parameter has one of the following types: `string`, `int`, `float`, `bool`, `date`, or `datetime`.

## Use a parameter

How a parameter is inserted depends on where you use it:

| Where | Example | How the value is inserted |
| --- | --- | --- |
| An expression | `filter: ts >= ${params.train_start}` | As a typed SQL literal, such as `DATE '2026-01-01'`. A value can never change the meaning of the expression around it. |
| The `path` of an external dataset | `path: exports/${run.date}/scores.parquet` | As text. |
| The `params` of a `python`, `train`, or `train_python` transform | `params: {start: "${params.train_start}"}` | With its type, when the value is exactly one variable. Otherwise as text. |

Besides the parameters, one variable is always available: `${run.date}`, the logical date of the run.

## Set a value for one build

The value of a parameter for a build is the default, then the override of the environment, then what you give for the build.

In the Studio, give a value in the plan dialog:

1. Click **Build**.
1. Click **Parameters, date and force**.
1. Enter a value in the field of the parameter. To set `${run.date}`, enter a date in the **Date of the run** field.

On the command line, use `--param` and `--date`. You can repeat `--param`:

```bash
datenstrecke build --param train_start=2026-06-01 --date 2026-12-26
```

A [trigger](../operate/triggers.md) can set parameters for its builds with its `params` field.

## Related pages

- See the [manifest reference](../reference/manifest.md) for the fields of a parameter.
- See [Expressions](../reference/expressions.md) for how variables behave in expressions.
- See [Branches and environments](../concepts/environments.md) for what else differs between `prod` and branches.
