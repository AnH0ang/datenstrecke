---
title: "Plan and run a build"
description: "Start a build from the Studio or the command line, read its plan, follow the run, and act on a failure."
---

A build brings nodes up to date.
You name the targets, or none to build everything that is stale, and datenstrecke plans the work: which nodes run, which ones reuse a snapshot, and why.
The plan is always shown before a build starts.

## Start a build in the Studio

1. Save your edits. A build doesn't include unsaved edits.
1. Start the build from one of the following places:

    | To build | Do this |
    | --- | --- |
    | Everything that is stale | On the **Flow** page, click **Build**. |
    | One node and what it needs | Select the node on the canvas, click the **Actions** button in the inspector, and then click **Build**. |
    | One dataset | On the page of the dataset, click **Build**. |
    | A new version of a model | On the **Models** page, click **Retrain**. |

1. Read the plan. Each row shows a node, the action, the reason, and how long the node usually takes.

    ![The plan for the first-steps environment: nine nodes with the action build and the reason never built](../images/build-plan.png)

1. Optional: To also rebuild a node that is rebuilt only on request, such as a model, select its **Also rebuild** checkbox.
1. Optional: To set parameters, the date of the run, or to force the build, click **Parameters, date and force**.
1. Click **Build**. The button shows how many nodes run.

If the button reads **Everything is current**, there's nothing to do.

To follow the build, click **Open run** in the message that appears, or go to **Runs**.

## Options of a build

| Option | Effect |
| --- | --- |
| A parameter | Overrides the value of the parameter for this build. See [Use parameters](../build/parameters.md). |
| **Date of the run** | Sets `${run.date}`. If you leave it empty, the date is today. |
| **Build the targets even if they are current** | Runs the targets again, even though a snapshot with the same fingerprint exists. Use it when something outside the fingerprint changed, such as the contents of a database with `refresh: never`. |

## Follow a run

The page of a run shows its nodes on a timeline, and as a graph on the **Graph** tab.
Click a node to see its log, its number of rows, its duration, its peak memory, and its fingerprint.

![A succeeded run: a timeline with a bar for each of nine nodes, the log of the churn_model node, and the facts of the run on the right](../images/run-detail.png)

A run has one of the following states:

| State | Meaning |
| --- | --- |
| `queued` | The run waits to be planned. |
| `running` | Nodes are running, or a node waits for an approval. |
| `succeeded` | Every node finished and every blocking check passed. |
| `failed` | A node failed, or a blocking check failed. |
| `cancelled` | Somebody cancelled the run. |

Each node of a run ends in one of these states: `built`, `reused`, `kept`, `inlined`, `failed`, or `skipped`. A node is skipped when a node that it reads failed.

To stop a run, click **Cancel run**. Snapshots that are already written stay, so a later build reuses them.

## Fix a failed run

1. On the page of the run, click the failed node and read its log and its error.
1. Fix the cause: the flow, the code, or the data.
1. Click **Build again**.

Nodes that finished are reused, so the new run goes on where the failed one stopped.

A failure of the infrastructure, such as a worker that stops, isn't a failure of the node. The node is tried again, up to its `retries`, and a run survives a restart of the workers.

## See all runs

The **Runs** page lists every build of the environment, newest first.
Filter the list by state, by who started the run, and by node. The **Timeline** view shows when the runs happened and how long they took.

![The Runs page for the first-steps environment with two succeeded runs, who started each one, its commit, and its duration](../images/runs.png)

## Build on the command line

In a project folder, the `build` command plans and runs in one step:

```bash
datenstrecke build
```

To build specific targets, name nodes or flows:

```bash
datenstrecke build scores_export model
```

To see the plan without running it, use `plan` with the same arguments:

```bash
datenstrecke plan --env prod --param train_start=2026-06-01
```

To start the build on a server instead, add `--remote`. The command then needs `DATENSTRECKE_URL` and `DATENSTRECKE_TOKEN`. See the [command-line reference](../reference/cli.md).

## Related pages

- See [Snapshots and builds](../concepts/snapshots.md) for how a plan is made.
- See [Run builds on a schedule](triggers.md) to build `prod` without a person.
- See [Look at datasets](datasets.md) to inspect what a build wrote.
