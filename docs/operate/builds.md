---
title: "Plan and run a build"
description: "Start a build from the Studio or the command line, read its plan, follow the run, and act on a failure."
---

A build brings datasets up to date.
You name the datasets that you want, or none to build everything that is stale, and datenstrecke plans the work as a list of steps: which transforms run, which ones reuse their snapshots, and why.
The plan is always shown before a build starts.

## Start a build in the Studio

1. Save your edits. A build doesn't include unsaved edits.
1. Start the build from one of the following places:

    | To build | Do this |
    | --- | --- |
    | Everything that is stale | On the **Flow** page, click **Build**. |
    | One dataset and what it needs | Select the dataset on the canvas, click the **Actions** button in the inspector, and then click **Build**. |
    | One dataset and everything after it | Select the dataset on the canvas and press <kbd>Shift+B</kbd>, or click **Build with everything after** in its menu. Transforms that run only on request, such as the training of a model, are left out unless you add them in the plan. |
    | One dataset | On the page of the dataset, click **Build**. |
    | A new version of a model | On the **Models** page, click **Retrain**. |

1. Read the plan. Each row shows a step, the action, the reason, and how long the step usually takes. A step is a transform with the datasets that it writes, or the read of a dataset from its connection.

    ![The plan for the first-steps environment: its steps with the action build and the reason never built](../images/build-plan.png)

1. Optional: To also run a transform that runs only on request, such as the training of a model, select its **Also run** checkbox.
1. Optional: To set parameters, the date of the run, or to force the build, click **Parameters, date and force**.
1. Click **Build**. The button shows how much there is to build.

If the button reads **Everything is current**, there's nothing to do.

To follow the build, click **Open run** in the message that appears, or go to **Runs**.

You don't have to wait for it. When a build that you started ends, a message says how it went, on whatever page of the Studio you are, also in another project. The message of a failed build stays until you close it. Runs of triggers and of other people send no such message. To hear of those, [set up notifications](notifications.md).

## Options of a build

| Option | Effect |
| --- | --- |
| A parameter | Overrides the value of the parameter for this build. See [Use parameters](../build/parameters.md). |
| **Date of the run** | Sets `${run.date}`. If you leave it empty, the date is today. |
| **Build the targets even if they are current** | Runs the targets again, even though nothing in their fingerprint changed. Use it when something outside the fingerprint changed, such as the contents of a database with `refresh: never`. The new rows are a [snapshot of their own](../concepts/snapshots.md#what-goes-into-a-fingerprint), so the next build also runs what reads them. |

## Follow a run

The page of a run shows its steps on a timeline, and as a graph on the **Graph** tab.
Click a step to see its log, its number of rows, its duration, its peak memory, and its fingerprint.
On the graph, a transform shows that it runs, and a dataset shows whether it's current.

![A succeeded run: a timeline with a bar for each step, the log of the selected step, and the facts of the run on the right](../images/run-detail.png)

A run has one of the following states:

| State | Meaning |
| --- | --- |
| `queued` | The run waits to be planned. |
| `running` | Steps are running, or a dataset waits for an approval. |
| `succeeded` | Every step finished and every blocking check passed. |
| `failed` | The run could not be planned, a step failed, or a blocking check failed. |
| `cancelled` | Somebody cancelled the run. |

Each step of a run ends in one of these states: `built`, `reused`, `kept`, `inlined`, `failed`, or `skipped`. A step is skipped when a step that it needs failed.

The datasets of one step become current together. If a blocking check fails on one of them, the step fails, and none of them becomes current.

To stop a run, click **Cancel run**. The run ends when all of its running steps have stopped, which can take a few seconds. Snapshots that are already written stay, so a later build reuses them.

## Fix a failed run

1. On the page of the run, click the failed step and read its log and its error. If the project has a language model, click **Explain** to let the [assistant](../build/assistant.md#find-out-why-a-build-failed) say what the cause is.
1. Fix the cause: the flow, the code, or the data.
1. Click **Build again**. The plan has the targets, the parameters, the date, and the force switch of the run, and you can change all but the targets.
1. Click **Build**.

If a parameter of the run doesn't exist anymore, or has another type now, the plan says that its value is left out.

Steps that finished are reused, so the new run goes on where the failed one stopped.

A failure of the infrastructure, such as a worker that stops, isn't a failure of the step. The step is tried again, up to the `retries` of its transform, and a run survives a restart of the workers.

## See all runs

The **Runs** page lists every build of the environment, newest first.
Filter the list by state, by who started the run, and by dataset or transform. The **Timeline** view shows when the runs happened and how long they took.

![The Runs page for the first-steps environment with two succeeded runs, who started each one, its commit, and its duration](../images/runs.png)

## Build on the command line

In a project folder, the `build` command plans and runs at once:

```bash
datenstrecke build
```

To build specific targets, name datasets. A flow, such as `model`, stands for everything in its file, and a transform for its outputs:

```bash
datenstrecke build churn_scores model
```

To also build everything that comes from a target, put a plus behind it:

```bash
datenstrecke build customers+
```

To see the plan without running it, use `plan` with the same arguments:

```bash
datenstrecke plan --env prod --param train_start=2026-06-01
```

To start the build on a server instead, add `--remote`. The command then needs `DATENSTRECKE_URL` and `DATENSTRECKE_TOKEN`. See the [command-line reference](../reference/cli.md).

## Related pages

- See [Snapshots and builds](../concepts/snapshots.md) for how a plan is made.
- See [Start builds with triggers](triggers.md) to build `prod` without a person.
- See [Look at datasets](datasets.md) to inspect what a build wrote.
