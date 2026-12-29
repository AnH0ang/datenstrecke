---
title: "Projects"
description: "A project is a git repository of flows, Python functions, and notebooks. Learn which files it holds and what each one is for."
---

A project is the unit of work and of access in datenstrecke.
It's a git repository, and everything that defines a pipeline is a file in it. The Studio, the command line, and a text editor all read and write the same files, so you can switch between them at any time.

![The Projects page with a card for each project that shows its description and its last run in prod](../images/projects.png)

## Project layout

The churn example shows every kind of file that a project can hold:

```text
churn/
├── datenstrecke.yaml        # The manifest: parameters, triggers, notifications
├── connections.yaml         # Connections for local runs
├── flows/
│   ├── features.yaml        # One flow: datasets and transforms
│   └── model.yaml
├── steps/
│   └── features.py          # Python functions that transforms run
├── notebooks/
│   └── explore_features.py  # marimo notebooks
├── tests/
│   ├── features.yaml        # Flow tests
│   └── fixtures/            # Rows for the tests
├── pyproject.toml           # Python dependencies
└── uv.lock                  # The locked versions of the dependencies
```

| Path | Holds |
| --- | --- |
| `datenstrecke.yaml` | The manifest. It names the project and defines parameters, triggers, and the notification rule. See the [manifest reference](../reference/manifest.md). |
| `flows/*.yaml` | The flows. Each file holds a description, datasets, and transforms. See [Flows and nodes](flows-and-nodes.md). |
| `steps/*.py` | Python functions that `python` and `train_python` transforms run, and that notebooks and tests can use. A `python` transform can also hold its code itself. See [Write a Python transform](../build/python-steps.md). |
| `notebooks/*.py` | marimo notebooks for exploring the data of the project. See [Explore data in a notebook](../build/notebooks.md). |
| `tests/*.yaml` | Flow tests, which run one transform on a few rows of fixture data. See [Test a flow](../build/flow-tests.md). |
| `connections.yaml` | The connections that the command line uses on your machine. The server has its own and doesn't read this file. See [Connections](../manage/connections.md). |
| `pyproject.toml`, `uv.lock` | The Python environment of the project. The Python code of transforms, the training of models, and notebooks run in it, on the server and on a laptop. |

Names are unique across all flows of a project, so a transform in one flow can read a dataset of another flow by its name.

## Create a project

In the Studio, click **New project** on the **Projects** page and choose where to start from:

| Start from | Creates |
| --- | --- |
| **Git repository** | A project from flows that already exist in a repository. For a private repository, add an access token. |
| **Empty** | A project with a manifest and a Python environment. Start with an upload or a connection. |
| **Example** | A project with demo data. Choose between **Churn**, which is small, and **Bike share**, which uses every feature. See [Example projects](../examples.md). |

On the command line, `datenstrecke init` creates the same files in a folder. See [Quickstart on a laptop](../quickstart-cli.md).

## Edit files in the Studio

Most edits happen on the canvas, but the **Files** page shows every file of the project and edits it as text.
Flow files get completion and validation from the schema of the file format.

![The Files page with the file tree of the project on the left and flows/features.yaml open in the editor](../images/files.png)

Every save is a commit on the branch that you work on. The `main` branch is read-only and changes only when you [publish a branch](../operate/publish.md).

## The Python environment

A project declares its dependencies in `pyproject.toml` and locks them in `uv.lock`.
The server installs the environment from the lockfile and never resolves versions itself, so a transform runs with the same packages everywhere.
Two things are the ones of the server: the `datenstrecke` package, and Python itself. See [Python environments](../self-hosting/architecture.md#python-environments).

A new project depends on `datenstrecke` with these extras:

| Extra | Brings |
| --- | --- |
| `ml` | scikit-learn, LightGBM, Optuna, and MLflow, to train models |
| `notebooks` | marimo |
| `databases` | The drivers for SQL Server, Oracle, Snowflake, BigQuery, and Databricks |
| `lakes` | Delta tables and Iceberg catalogs |

An environment without the extras that a project doesn't need installs faster. Only the package itself is required.

To change a dependency, edit it in a checkout of the project and push both files:

1. In the project folder, add the package:

    ```bash
    uv add PACKAGE
    ```

    Replace `PACKAGE` with the name of the package, such as `xgboost`.

1. Commit `pyproject.toml` and `uv.lock` to your branch on the server:

    ```bash
    datenstrecke push BRANCH
    ```

    Replace `BRANCH` with the name of your branch.

To see the locked packages of a branch, go to **Settings** > **Python environment**.

## Related pages

- See [Flows and nodes](flows-and-nodes.md) for what goes into a flow file.
- See [Branches and environments](environments.md) for how branches keep work apart.
- See [Members and roles](../manage/members.md) to decide who can read and change a project.
