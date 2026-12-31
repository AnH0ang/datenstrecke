---
title: "Projects"
description: "A project is a git repository of flows, Python functions, and notebooks. Learn which files it holds and what each one is for."
---

A project is the unit of work and of access in datenstrecke.
It's a git repository, and everything that defines a pipeline is a file in it. The Studio, the command line, and a text editor all read and write the same files, so you can switch between them at any time.

![The Projects page with a card for each project that shows its description and its last run in prod](../images/projects.png)

## Project layout

The churn example shows most kinds of files that a project can hold:

```text
churn/
├── README.md                # What the project is for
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
| `README.md` | What the project is for and where to start, as Markdown. The **Overview** page shows it. See [Describe a project](#describe-a-project). |
| `AGENTS.md` | Optional: rules for the assistant and for other AI agents that change the project. See [Give the project rules](../build/assistant.mdx#give-the-project-rules). |
| `datenstrecke.yaml` | The manifest. It names the project and defines parameters, triggers, and the notification rules. See the [manifest reference](../reference/manifest.md). |
| `flows/*.yaml` | The flows. Each file holds a description, datasets, and transforms. See [Flows and nodes](flows-and-nodes.md). |
| `steps/*.py` | Python functions that `python` and `train_python` transforms run, and that notebooks and tests can use. A `python` transform can also hold its code itself. See [Write a Python transform](../build/python-steps.mdx). |
| `notebooks/*.py` | marimo notebooks for exploring the data of the project. See [Explore data in a notebook](../build/notebooks.md). |
| `tests/*.yaml` | Flow tests, which run one transform on a few rows of fixture data. See [Test a flow](../build/flow-tests.md). |
| `reports/*.yaml` | Reports: pages of charts, tables, and texts for people who read results. See [Share results in a report](../operate/reports.mdx). |
| `connections.yaml` | The connections that the command line uses on your machine. The server has its own and doesn't read this file. See [Connections](../manage/connections.md). |
| `pyproject.toml`, `uv.lock` | The Python environment of the project. Every transform runs in it, on every worker and on a laptop. |

Names are unique across all flows of a project, so a transform in one flow can read a dataset of another flow by its name.

## Create a project

In the Studio, click **New project** on the **Projects** page and choose where to start from. The project belongs to your [organization](../manage/organizations.md).

| Start from | Creates |
| --- | --- |
| **Git repository** | A project from flows that already exist in a repository. For a private repository, add an access token. |
| **Empty** | A project with a manifest and a Python environment. Start with an upload or a connection. |
| **Example** | A project with demo data. Choose between **Churn**, which is small, **Bakery**, which forecasts sales, and **Bike share**, which uses every feature. See [Example projects](../examples.md). |

Triggers that the project comes with are [paused](../operate/triggers.md#create-a-trigger-in-the-studio) until you resume them.

On the command line, `datenstrecke init` creates the same files in a folder. See [Quickstart on a laptop](../quickstart-cli.md).

## Describe a project

A project opens on its **Overview** page, which shows the file `README.md` of the branch, the flows, and the [certified datasets](../operate/datasets.mdx#say-who-answers-for-a-dataset).
To write a README, switch to a branch, and then click **Start one**, or **Edit** if there is one already.

![The Overview page of the bike share example: its README with links to datasets and flows, and beside it the list of its flows and the certified datasets](../images/project-overview.png)

A README is Markdown, as on a git host. Link to a part of the project by its file, and the link works in both places:

```markdown title="README.md"
Start with [`features`](flows/features.yaml#features), which has one row per customer.
The [model](flows/model.yaml) reads it. The functions are in [`steps/features.py`](steps/features.py).
```

| A link to | Leads in the Studio to |
| --- | --- |
| `flows/model.yaml` | The flow on the canvas. |
| `flows/features.yaml#features` | The page of the dataset, or the transform on the canvas. |
| Any other file of the project | The file on the **Files** page. |

The name of a dataset or a transform in backticks is a link as well.

The descriptions of flows, datasets, transforms, columns, and parameters are Markdown, too, and their links work the same way. Where a description has only one line, such as in a list, only its emphasis is shown.

HTML in such a text isn't run, and a picture is replaced by its description, so that a text can't tell another server who reads it.

## Copy a project

A copy is a project of its own. Use one to try a larger change, or to give another team the same start.

1. On the **Projects** page, click the **Copy** button of the project. The same button is in **Settings** > **General**.
1. Enter a key for the new project.
1. To take the data along, keep **Copy the uploaded files** selected. It also copies the folders of [`local` connections](../reference/connections.md#local).
1. Click **Copy project**.

What the copy gets:

| Part of the project | In the copy |
| --- | --- |
| Files | Everything on `main`, with its history. The first commit of the copy changes the name in the manifest. Other branches stay behind. |
| Uploaded files, and the folders of `local` connections | Copied if you choose it. The copy has its own files, so a change in one project doesn't reach the other. |
| Connections | Copied with their settings and without their secrets. For one that leads to a [shared connection](../self-hosting/shared-connections.md), an administrator has to let the copy use it. Except for `local` folders, they lead to the same places as before. |
| [Datasets of other projects](../operate/share-data.md) | Not readable, because the other project shares them with the original by its name. The Studio lists them, so that you can ask for them. |
| Triggers | Copied and paused, so that nothing runs by itself. Resume them on the **Triggers** page. A trigger that is [started by a call](../operate/triggers.md#by-a-call-from-outside) needs a new address. |
| Snapshots, models, and runs | Not copied. A build makes the data and the models again. |
| Members, tokens, notification channels, and models of the assistant | Not copied. You're the administrator of the copy. |
| The [git host](../manage/git-host.md) | Not copied, because two projects would work on the same branches. |

:::warning

A build of `prod` in the copy writes to the places that its connections lead to. If a connection needs no secret, such as a bucket that the server may use by itself, that is the same place as in the original. Change these connections before you build `prod`.

:::

You need the [scope](../reference/scopes.md) `project:create`, and `flow:read` and `connection:read` in the project that you copy. To take the data along, you also need `dataset:export` in `prod`, because you can read everything in your copy.

## Export a project

Under **Settings** > **General**, **Export the project** downloads everything as one ZIP file:

| In the file | Holds |
| --- | --- |
| `repository.git` | All branches with their history. `git clone repository.git` makes a folder to work in. |
| `data` | Uploaded files, and the folders of `local` connections |
| `snapshots` | A Parquet file for each table that an environment holds now |
| `models` | The current models, in the format of MLflow |
| `project.json` | Settings, members, connections, and channels, without secrets |
| `*.jsonl` | Runs, steps, check results, approvals, usage, and the audit log |

It takes the rights to change the project, to read its members, connections, and audit log, and to download rows in every environment. The `admin` role has them all.

## Edit files in the Studio

Most edits happen on the canvas, but the **Files** page shows every file of the project and edits it as text.
Flow files and reports get completion and validation from the schema of the file format.

![The Files page with the file tree of the project on the left and flows/features.yaml open in the editor](../images/files.png)

Every save is a commit on the branch that you work on. The `main` branch is read-only and changes only when you [publish a branch](../operate/publish.md).
A dot marks a file with unsaved edits. Before you leave the page, the Studio asks whether to discard them.

## The Python environment

A project declares its dependencies in `pyproject.toml` and locks their versions in `uv.lock`.
Every worker installs the environment from the lockfile, so a transform runs with the same packages everywhere.

### Change packages in the Studio

You need a branch other than `main` and the [scope](../reference/scopes.md) `code:write`.

1. Go to **Settings** > **Python environment**.
1. Click **Add package**, or click **Change** or **Remove** in the row of a package.
1. Enter the name of the package. To get another version than the newest one that fits, enter a version, such as `2.1`, or a range, such as `>=2,<3`.
1. Click **Add package**.

A worker then does three things, and the page shows how far it is:

1. It finds versions that fit together. Every other package keeps its version if it can.
1. It installs them, so that the next build starts at once.
1. It commits `pyproject.toml` and `uv.lock` to your branch.

If a step fails, nothing is committed. The page says why, and **What uv printed** has the details. One change runs at a time on each branch, and `prod` gets the packages when you [publish the branch](../operate/publish.md).

The package `datenstrecke` runs the project, so you can't remove it, and its version comes from the server. You can change its extras: `ml` brings what training needs, and the driver of a [connection type](../reference/connections.md#databases) is an extra with the name of the type, such as `snowflake`.

The page changes the `dependencies` of the project. For anything else, such as a package from a git repository or a private index, edit the files on a laptop.

### Change packages on a laptop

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

## Related pages

- See [Flows and nodes](flows-and-nodes.md) for what goes into a flow file.
- See [Branches and environments](environments.md) for how branches keep work apart.
- See [Members and roles](../manage/members.md) to decide who can read and change a project.
