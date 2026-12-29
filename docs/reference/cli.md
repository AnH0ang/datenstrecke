---
title: "Command line"
description: "Every command of the datenstrecke command line with its arguments, options, and exit codes."
---

The `datenstrecke` command works on a project folder.
It needs no server: it reads the files, keeps snapshots and pointers in the `.datenstrecke` folder of the project, and tracks models there too.
Three commands, `push`, `build --remote`, and `mcp`, talk to a server.

```bash
datenstrecke COMMAND [ARGUMENTS] [OPTIONS]
```

The command is also available under the short name `ds`.

## Install

The command is part of the Python package `datenstrecke` on [PyPI](https://pypi.org/project/datenstrecke/), which has builds for Linux, for macOS on Apple silicon, and for Windows on x64.

[uv](https://docs.astral.sh/uv/) runs it without an installation:

- Outside a project, `uvx datenstrecke` downloads it.
- In a project folder, `uv run datenstrecke` runs the version in the lockfile of the project.

To install it into a Python environment, run `uv add datenstrecke` or `pip install datenstrecke`.

The command is a program of its own, and starts Python only for the code of a project, for models, and for the [connections that need it](connections.md#types-that-need-python). It uses the first of the following that exists:

1. The interpreter in the environment variable `DATENSTRECKE_PYTHON`
1. The active virtual environment
1. The `.venv` folder of the project

`uv run` activates the environment of the project, so there's nothing to set up.

## Common options

Most commands accept the following options:

| Option | Default | Description |
| --- | --- | --- |
| `--env ENV` | `dev` | The environment: `prod`, or any other name, such as the name of a branch. It selects the pointers and the parameter overrides. |
| `--param NAME=VALUE` | | The value of a parameter for this command. You can repeat the option. |
| `--date DATE` | Today | The logical date of the run, as `2026-12-26`. It's the value of `${run.date}`. |
| `--project FOLDER`, `-C FOLDER` | The current folder | The project folder. The command also looks for `datenstrecke.yaml` in the parent folders. |

## init

Creates a project in a new folder.

```bash
datenstrecke init NAME [--template TEMPLATE]
```

| Argument or option | Default | Description |
| --- | --- | --- |
| `NAME` | | The folder to create. Its name becomes the key of the project. The folder must be empty or not exist. |
| `--template TEMPLATE` | `empty` | `empty` creates a manifest and a Python environment. `churn` and `bikeshare` create an [example project](../examples.md) with demo data. |

The command runs `uv lock` in the new folder. If uv is missing or can't reach PyPI, the command still creates the project and prints a warning. Run `uv lock` in the folder later.

## check

Validates the files, the inputs and outputs of every transform, the expressions, and the schema of every dataset, without reading data.

```bash
datenstrecke check [--json]
```

The command prints one line per problem with its file and line, and exits with code 2 if there's an error.
If there's none, it prints what it checked:

```text
ok      11 datasets and 8 transforms in 2 flows
```

With `--json`, it prints one JSON document with the fields `diagnostics`, `schemas`, and `ops`. They hold the same as in the [HTTP API](http-api.md#the-check).

## plan

Shows what a build would do, and why.

```bash
datenstrecke plan [TARGETS] [--force] [--json]
```

| Argument or option | Description |
| --- | --- |
| `TARGETS` | Datasets. A transform also works and stands for its outputs, and so does a flow, which is named by its file name, such as `model` or `flows/model.yaml`. With a plus at its end, as in `customers+`, a target also stands for everything that comes from it, except what is rebuilt only on request. Without targets, the plan covers everything that isn't rebuilt only on request. |
| `--force` | Plans to build the targets even if they're current. |
| `--json` | Prints the plan as one JSON document. Its `steps` have the fields of a [step in the HTTP API](http-api.md#steps), and some more. |

The command prints one line per step: a transform with the datasets that it writes, or the read of a dataset from its connection. Each line shows the action, the transform or the dataset that is read, the fingerprint, and the reason:

```text
  inline customers          00a60a83a981  read in place
  inline events             779b645f3bfb  read in place
  build  summarize_activity 8ceff173a5a9  never built
  build  join_features      05acf02e6948  never built
```

See [Snapshots and builds](../concepts/snapshots.md#the-plan).

## build

Brings datasets up to date, on this machine or on a server.

```bash
datenstrecke build [TARGETS] [--force] [--approve DATASET] [--json] [--remote]
```

| Argument or option | Description |
| --- | --- |
| `TARGETS` | Datasets, transforms, or flows, as for `plan`. |
| `--force` | Builds the targets even if they're current. |
| `--approve DATASET` | Approves a dataset that waits for a person. You can repeat the option. |
| `--json` | Prints nothing until the build has ended, and then a JSON list with one entry per step. |
| `--remote` | Starts the build on the server instead, in the environment that `--env` names, and prints the ID of the run. |
| `--url URL` | The address of the server. Defaults to `DATENSTRECKE_URL`. |
| `--token TOKEN` | A token. Defaults to `DATENSTRECKE_TOKEN`. |

A local build prints one line per step and each failing check under its step. What a transform logs goes to standard error. The command exits with code 1 if a step fails or waits for an approval.

```text
  built  summarize_activity 8ceff173a5a9  rows=4823
  built  join_features      05acf02e6948  rows=5000
```

## preview

Prints the first rows of a dataset, without building it.

```bash
datenstrecke preview DATASET [--rows ROWS]
```

| Argument or option | Default | Description |
| --- | --- | --- |
| `DATASET` | | The dataset. |
| `--rows ROWS` | `10` | The number of rows to print. |

What the preview reads is cut at 100,000 rows, so a preview of a large flow is fast but can differ from the build.

## export

Prints a `query` or `sql` transform, or one that is a single op such as `join`, as Polars code. The arguments of the function are the input ports of the transform.

```bash
datenstrecke export TRANSFORM
```

For the name of a model, it prints the [training code](../models/versions.md#get-the-training-code) of the current version, as a marimo notebook:

```bash
datenstrecke export churn_model > notebooks/train_churn_model.py
```

## test

Runs the flow tests in `tests/*.yaml` against their fixtures. See [Test a flow](../build/flow-tests.md).

```bash
datenstrecke test
```

The command exits with code 1 if a test fails.

## fmt

Rewrites the manifest and the flow files in the canonical style: fixed indentation, common fields first, and one blank line between datasets and between transforms. Comments stay.

```bash
datenstrecke fmt [--check]
```

With `--check`, the command changes nothing and exits with code 1 if a file would change. Use it in CI.

## migrate

Upgrades the files of a project to the current format version.

```bash
datenstrecke migrate
```

Format version 2 is the current one, so the command has nothing to do for a project that the check accepts:

```text
Format version 2 is current. Nothing to migrate
```

The command doesn't rewrite files of format version 1. See [Format version](manifest.md#format-version) for what to change by hand.

## push

Commits the files of the project folder to a branch on the server.

```bash
datenstrecke push BRANCH [--message MESSAGE]
```

| Argument or option | Default | Description |
| --- | --- | --- |
| `BRANCH` | | The branch on the server. |
| `--message MESSAGE`, `-m MESSAGE` | `Push from the command line` | The message of the commit. |
| `--url URL` | `DATENSTRECKE_URL` | The address of the server. |
| `--token TOKEN` | `DATENSTRECKE_TOKEN` | A token. See [Tokens](../manage/tokens.md). |

The command sends the text files of the folder, except what's in `.git`, `.venv`, `.datenstrecke`, `node_modules`, and `__pycache__`. It doesn't delete a file on the branch that the folder doesn't have. It prints the commit, or `Nothing to push` if the branch already has the same files.

## mcp

Runs the MCP server, with which an AI agent works on a project of a datenstrecke server. A client such as Claude Code starts this command and talks to it over standard input and output. See [MCP server](mcp.md).

```bash
datenstrecke mcp
```

| Option | Default | Description |
| --- | --- | --- |
| `--url URL` | `DATENSTRECKE_URL` | The address of the server. |
| `--token TOKEN` | `DATENSTRECKE_TOKEN` | A token. It decides which project the agent works on, and what it may do. |

The command needs the extra `mcp` of the package, `datenstrecke[mcp]`, in the [Python environment](#install) that it uses.

## serve

Answers notebooks and scripts on this machine. `datenstrecke.dataset` and `datenstrecke.model` start this command by themselves, so you don't need to run it.

```bash
datenstrecke serve [--env ENV] [--project FOLDER]
```

The command listens on a free port that only this machine can reach. The first line that it prints is a JSON object with the `url` and the `token` for requests. It ends when its standard input is closed.

| Address | Answers with |
| --- | --- |
| `GET /nodes/NODE/data` | The current rows of a dataset, as a Parquet file. |
| `GET /models/NODE/current` | The current version of a model, and where MLflow keeps it. |
| `GET /models/NODE/sample` | Some of the rows that the model was trained on, as an Arrow stream. |

With `?env=ENV`, a request reads another environment.

## Environment variables

| Variable | Used by | Description |
| --- | --- | --- |
| `DATENSTRECKE_URL` | `push`, `build --remote`, `mcp`, notebooks and scripts | The address of the server. If it's set, notebooks and scripts [read from the server](python-api.md#which-environment-is-read). |
| `DATENSTRECKE_TOKEN` | `push`, `build --remote`, `mcp`, notebooks and scripts | A token for the project. |
| `DATENSTRECKE_ENV` | Notebooks and scripts | The environment that `datenstrecke.dataset` and `datenstrecke.model` read. The default is `dev`. |
| `DATENSTRECKE_PYTHON` | Every command that runs Python | The Python interpreter, in the place of the active environment. |

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Success. |
| `1` | A step, a check, or a test failed, or a dataset waits for an approval. Also: `fmt --check` found a file to change. |
| `2` | The project is invalid, the server refused a request, or the command can't run as given. |

## Local state

A project folder keeps its state in `.datenstrecke`, which belongs in `.gitignore`:

| Path | Holds |
| --- | --- |
| `.datenstrecke/store` | The snapshots. |
| `.datenstrecke/pointers` | The current snapshot of each dataset, per environment. |
| `.datenstrecke/mlflow` | The models and their versions. |

To start over, delete the folder. The next build computes everything again.
