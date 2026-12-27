A project is the unit of work and of access in datenstrecke. It's a git repository, and everything that defines a pipeline is a file in it. The Studio, the command line, and a text editor all read and write the same files, so you can switch between them at any time.

[![The Projects page with a card for each project that shows its description and its last run in prod](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/projects.png>)](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/projects.png>)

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
| `datenstrecke.yaml` | The manifest. It names the project and defines parameters, triggers, and the notification rule. See the [manifest reference](<https://anh0ang.github.io/datenstrecke/v0.2.0/reference/manifest/index.md>). |
| `flows/*.yaml` | The flows. Each file holds a description, datasets, and transforms. See [Flows and nodes](<https://anh0ang.github.io/datenstrecke/v0.2.0/concepts/flows-and-nodes/index.md>). |
| `steps/*.py` | Python functions that `python` and `train_python` transforms run, and that notebooks and tests can use. A `python` transform can also hold its code itself. See [Write a Python transform](<https://anh0ang.github.io/datenstrecke/v0.2.0/build/python-steps/index.md>). |
| `notebooks/*.py` | marimo notebooks for exploring the data of the project. See [Explore data in a notebook](<https://anh0ang.github.io/datenstrecke/v0.2.0/build/notebooks/index.md>). |
| `tests/*.yaml` | Flow tests, which run one transform on a few rows of fixture data. See [Test a flow](<https://anh0ang.github.io/datenstrecke/v0.2.0/build/flow-tests/index.md>). |
| `connections.yaml` | The connections that the command line uses on your machine. The server has its own and doesn't read this file. See [Connections](<https://anh0ang.github.io/datenstrecke/v0.2.0/manage/connections/index.md>). |
| `pyproject.toml`, `uv.lock` | The Python environment of the project. Every transform runs in it, on every worker and on a laptop. |

Names are unique across all flows of a project, so a transform in one flow can read a dataset of another flow by its name.

## Create a project

In the Studio, click **New project** on the **Projects** page and choose where to start from:

| Start from | Creates |
| --- | --- |
| **Git repository** | A project from flows that already exist in a repository. For a private repository, add an access token. |
| **Empty** | A project with a manifest and a Python environment. Start with an upload or a connection. |
| **Example** | A project with demo data. Choose between **Churn**, which is small, and **Bike share**, which uses every feature. See [Example projects](<https://anh0ang.github.io/datenstrecke/v0.2.0/examples/index.md>). |

On the command line, `datenstrecke init` creates the same files in a folder. See [Quickstart on a laptop](<https://anh0ang.github.io/datenstrecke/v0.2.0/quickstart-cli/index.md>).

## Edit files in the Studio

Most edits happen on the canvas, but the **Files** page shows every file of the project and edits it as text. Flow files get completion and validation from the schema of the file format.

[![The Files page with the file tree of the project on the left and flows/features.yaml open in the editor](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/files.png>)](<https://anh0ang.github.io/datenstrecke/v0.2.0/images/files.png>)

Every save is a commit on the branch that you work on. The `main` branch is read-only and changes only when you [publish a branch](<https://anh0ang.github.io/datenstrecke/v0.2.0/operate/publish/index.md>).

## The Python environment

A project declares its dependencies in `pyproject.toml` and locks them in `uv.lock`. Workers install the environment from the lockfile and never resolve versions themselves, so a transform runs with the same packages everywhere.

To change a dependency, edit it in a checkout of the project and push both files:

1. In the project folder, add the package:

   ```bash
   uv add PACKAGE
   ```

   Replace `PACKAGE` with the name of the package, such as `xgboost`.
2. Commit `pyproject.toml` and `uv.lock` to your branch on the server:

   ```bash
   datenstrecke push BRANCH
   ```

   Replace `BRANCH` with the name of your branch.

To see the locked packages of a branch, go to **Settings** \> **Python environment**.

## Related pages

- See [Flows and nodes](<https://anh0ang.github.io/datenstrecke/v0.2.0/concepts/flows-and-nodes/index.md>) for what goes into a flow file.
- See [Branches and environments](<https://anh0ang.github.io/datenstrecke/v0.2.0/concepts/environments/index.md>) for how branches keep work apart.
- See [Members and roles](<https://anh0ang.github.io/datenstrecke/v0.2.0/manage/members/index.md>) to decide who can read and change a project.
