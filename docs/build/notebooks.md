---
title: "Explore data in a notebook"
description: "Open a marimo notebook inside the Studio or on a laptop and read the snapshots and models of a project."
---

A project can hold [marimo](https://marimo.io) notebooks in its `notebooks/` folder.
A notebook is a Python file, so it lives in git with the flows and shows up in a diff like any other file.
Inside a notebook, the `datenstrecke` package reads the current snapshots and models of the environment that you work in.

For a chart, a filter, or an SQL query, you don't need a notebook. See [Explore data](../operate/explore-data.md).

## Open a notebook in the Studio

1. Click **Notebooks** in the sidebar.
1. Click **Open** next to a notebook.

The Studio starts a session with the Python environment of the project, and shows the notebook inside the page. The first session of a project can take some minutes, because the environment is installed first.

![A marimo notebook that runs inside the Studio, with cells that import datenstrecke and read the features dataset](../images/notebook.png)

To end the session, click **Stop session**. When a session stops, the Studio commits the notebooks that you changed to your branch.
A session also stops when nobody has had the notebook open for 30 minutes, and after 12 hours at the latest.

If somebody else changed the same notebook on the branch, the Studio merges both changes. If they don't fit together, your version is saved as a second notebook beside the other one.

!!! note

    Changes that you make in a session on the `main` branch aren't kept. Switch to a branch before you edit a notebook. To save changes, you also need the scope `code:write`.

Only the person who started a session can reach it.

To open a session, you need the scope `notebook:run`. The preset `developer` and `admin` roles have it.

## Create a notebook

1. On the **Notebooks** page, click **New notebook**.
1. Enter a name, with lowercase letters, digits, and underscores.
1. Optional: Under **Start with a dataset**, choose a dataset. The new notebook then starts with a cell that loads it.
1. Click **Create and open**.

To start from a dataset instead, open its page under **Datasets** and click **Open in a notebook**.

## Read data and models

Import the package and ask for a dataset by its name:

```python
import datenstrecke as ds

features = ds.dataset("features_binned").collect()
test = ds.dataset("churn_test")
model = ds.model("churn_model")

scored = model.predict(features)
```

| Function | Returns |
| --- | --- |
| `ds.dataset(name)` | The current snapshot of a dataset as a Polars `LazyFrame`. |
| `ds.model(name)` | The current version of a model. Its `predict` method takes a `DataFrame` and returns it with a `prediction` column. |

Both functions take the name of a dataset and read the environment of the session. A notebook that you open on the `first-steps` branch reads the snapshots of `first-steps`.
If a dataset has no snapshot in the environment yet, build it first. A dataset that is read from files keeps no snapshot unless you set `stored: true` on it, so `ds.dataset` can't return it.

### What a notebook can read

A session gets a token of its own, which ends with the session. The token can only read, and only what you can read yourself:

| To | You need |
| --- | --- |
| Read a dataset with `ds.dataset`, which returns all of its rows | `dataset:export` |
| Load a model with `ds.model`, which brings some rows of its training data | `model:read` and `dataset:export` |

`dataset:preview` isn't enough for either. The preset `developer` and `admin` roles have all three scopes. If a scope is missing, the function fails with a message such as `Missing scope dataset:export`.
Each dataset that a notebook reads is recorded in the [audit log](../manage/audit-log.md) under your name.

## Work on a laptop

In a project folder, the same notebook reads the snapshots of your local builds:

```bash
uv run marimo edit notebooks/explore_features.py
```

The notebook reads the local `dev` environment. To read another one, set `DATENSTRECKE_ENV` before you start marimo.

If `DATENSTRECKE_URL` is set, for example because you [push from the same terminal](../quickstart-cli.md#send-the-project-to-a-server), the notebook reads from that server instead. See [Which environment is read](../reference/python-api.md#which-environment-is-read).

## Related pages

- See the [Python API reference](../reference/python-api.md) for `dataset`, `model`, and `Model`.
- See [Look at datasets](../operate/datasets.md) to inspect a snapshot without code.
