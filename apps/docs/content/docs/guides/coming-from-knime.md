---
title: "Coming from KNIME"
description: "Find the counterpart of each KNIME node, and run your pipelines on a schedule on your own machine."
---

If you know KNIME, you know most of datenstrecke already: you build a flow on a canvas and look at the rows after each step.
This page says what is called differently, which op takes the place of which node, and how to run a pipeline without anybody clicking.

There's no importer for KNIME workflows. You rebuild a workflow, and a chain of small nodes usually becomes one transform.

## What is called differently

| KNIME | datenstrecke | What differs |
| --- | --- | --- |
| Workflow | [Flow](../concepts/flows-and-nodes.md) | A flow is a YAML file in git, so you can read what changed between two versions. |
| Workspace, workflow group | [Project](../concepts/projects.md) | A project is a git repository with its flows, its Python code, and its settings. |
| Node | [Transform, or op](../build/transform-data.mdx#choose-between-a-node-and-a-step) | One transform can hold a list of ops, so ten small nodes often become one box on the canvas. |
| Output table of a node | [Dataset](../reference/datasets.md) | Each transform writes datasets with names, and other flows can read them. |
| Executed, not executed | [Current, stale](../concepts/snapshots.md) | A build works out by itself what is out of date, and runs only that. |
| Flow variable | [Parameter](../build/parameters.md) | Parameters belong to the project and have a type. |
| Metanode | [Group](../build/edit-flows.mdx#show-less-of-a-large-flow) | A group is a frame that you can collapse. |
| Python Script | [`python` transform](../build/python-steps.mdx) | The function is a file in the project, and it gets Polars data frames. |

## Which op replaces which node

| KNIME node | In datenstrecke |
| --- | --- |
| Excel Reader, CSV Reader | Drag the file onto the canvas, or read it from a [connection](../manage/connections.md) |
| DB Table Selector | An external dataset with a [database connection](../reference/connections.md#databases) |
| Row Filter | [`filter`](../reference/ops.md#filter) |
| Column Filter | [`select`](../reference/ops.md#select) or [`drop`](../reference/ops.md#drop) |
| Column Renamer | [`rename`](../reference/ops.md#rename) |
| Expression, Math Formula, String Manipulation | [`with_columns`](../reference/ops.md#with_columns), with an expression in SQL |
| Rule Engine | [`case`](../reference/ops.md#case) |
| Missing Value | [`fill_null`](../reference/ops.md#fill_null) or [`drop_nulls`](../reference/ops.md#drop_nulls) |
| Joiner, Value Lookup | [`join`](../reference/ops.md#join) |
| Concatenate | [`concat`](../reference/ops.md#concat) |
| GroupBy | [`group_by`](../reference/ops.md#group_by) |
| Pivot, Unpivot | [`pivot`](../reference/ops.md#pivot), [`unpivot`](../reference/ops.md#unpivot) |
| Sorter | [`sort`](../reference/ops.md#sort) |
| Duplicate Row Filter | [`unique`](../reference/ops.md#unique) |
| Table Partitioner | [`split`](../reference/transforms.md#split) |
| Random Forest Learner and the other learners | [`train`](../models/train.md), or [`train_auto`](../models/train-auto.md) to compare several algorithms |
| The predictors | [`predict`](../reference/transforms.md#predict) |
| Scorer | [`evaluate`](../reference/transforms.md#evaluate) |
| Excel Writer, CSV Writer | An external dataset that a transform writes. See [File formats](../reference/file-formats.md) |

For everything else, see [the list of ops](../build/transform-data.mdx#the-ops), or write a step in [SQL](../build/transform-data.mdx#write-a-sql-transform) or [Python](../build/python-steps.mdx).

## Run a pipeline on a schedule

KNIME [stopped supporting batch execution](https://forum.knime.com/t/batch-execution-no-longer-supported/91773) in April 2026, so the Analytics Platform no longer runs a workflow from the command line. datenstrecke has two ways, and both run on your own machines.

**From the command line**, with the scheduler that you already have. The engine needs no server:

```bash
cd my-project
uv run datenstrecke build --param region=north
```

The command exits with an error code when a step or a check fails, so cron, the Windows Task Scheduler, or a CI job can tell. A run at five o'clock every morning is one line in `crontab`:

```text title="crontab"
0 5 * * * cd /srv/my-project && /usr/local/bin/uv run datenstrecke build
```

Cron knows only a few folders, so give it the full path of `uv`, which `which uv` prints.

See [Quickstart on a laptop](../quickstart-cli.md) and the [command-line reference](../reference/cli.md#build).

**With a trigger**, on a server of your own. A [trigger](../operate/triggers.md) starts a build at a time, when new files arrive, after another trigger, or by a call from outside. The server keeps the history of all runs, and can [tell you](../operate/notifications.md) when one fails.

## What works differently

- **You work on a branch.** `main` is what runs in production, and you can't edit it directly. You change a [branch](../concepts/environments.md), which has its own data, and [publish](../operate/publish.md) it.
- **Results are kept.** You don't reset nodes. A step that has nothing new to do is skipped, on every branch.
- **There are no loops and no switches.** To treat many files alike, [read them as one dataset](../reference/file-formats.md#read-several-files). To treat many columns alike, use [`across`](../reference/ops.md#across). Anything else is a [Python step](../build/python-steps.mdx).
- **A flow can't hold another flow.** There's no counterpart to a component that you share between workflows. To reuse logic, put a function into the project and call it from several `python` transforms.

## What's next

- Start the Studio with the [quickstart](../quickstart.md).
- See [Transform data](../build/transform-data.mdx) for the query builder.
- See [Example projects](../examples.md) for finished flows to look at.
