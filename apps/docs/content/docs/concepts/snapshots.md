---
title: "Snapshots and builds"
description: "Every result is an immutable snapshot with a fingerprint. Learn how a build decides what to run and what to reuse."
---

When a transform runs, it writes a snapshot for each dataset in its outputs: an immutable copy of the result.
The engine identifies each snapshot by a fingerprint, which is a hash of everything that the result was made from.
Two results with the same fingerprint are the same, so the engine computes them once and reuses them everywhere.

## Steps

A build works in steps. A step is one of the following:

- A transform with the datasets that it writes.
- The read of a dataset from its connection, for a dataset that no transform writes.

A step has one fingerprint, and the datasets of the step share it.

## What goes into a fingerprint

The fingerprint of a step covers the following parts:

| Part | Changes when |
| --- | --- |
| Definition | You edit a field of the transform that decides its outputs, or the place of an external dataset. |
| Variables | The value of a parameter or of `${run.date}` that the step uses changes. |
| Inputs | A dataset that the transform reads gets a new fingerprint. |
| Source | The files behind a dataset that is read from a connection change, or the refresh interval of a dataset that is read from a database or a web service passes. |
| Code | The code of a `python` transform, or a project module that it imports, changes. |
| Dependencies | The lockfile changes. This part applies to `python` transforms. |

Settings that don't change the data, such as `description`, `checks`, and `pool`, aren't part of the fingerprint.

For files, the source part comes from the size and the modification time or ETag of each file, so the engine notices new data without reading it.

If you [force a build](../operate/builds.mdx#options-of-a-build), the step runs again although no part has changed.
The new snapshot then gets a fingerprint of its own, because a snapshot is never overwritten:

- Its checks run on the new rows, and it needs an approval of its own. If a check fails, the old rows stay current.
- What reads the dataset is stale afterwards, as after any other new snapshot.
- Other environments keep the rows that they point at. An environment that needs the dataset for the first time takes the newest snapshot that passed its checks.

## The plan

A build starts with a plan.
The plan lists every step that the targets need and gives each one an action and a reason. Nothing runs until you start the build.

![The plan dialog in the Studio with one row for each step: its name, the action, the reason, and the usual duration](../images/build-plan.png)

| Action | Meaning |
| --- | --- |
| `build` | The step runs and writes new snapshots. |
| `reuse` | Snapshots with this fingerprint exist. The engine points to them and computes nothing. |
| `keep` | The step doesn't run, and its datasets stay as they are. Either the transform runs only on request and already has snapshots, or it's [disabled](../build/edit-flows.mdx#leave-a-transform-out-of-a-build), or it needs a disabled transform that was never built. |
| `inline` | The step stores no snapshot. A dataset that is read from files is scanned in place, and a dataset with `stored: false` is computed as a part of the transforms that read it. |

The reason says what changed, in words such as the following:

- `never built`
- `definition changed`
- `train_start changed to 2026-01-01`
- `source changed`
- `code changed`
- `upstream rebuilt: features`
- `disabled`

To see the plan on the command line, run `datenstrecke plan`.

## Targets

The targets of a build are datasets. The plan holds the steps that write them and everything that those steps need.
You can also name a transform, which stands for its outputs, or a flow file, which stands for everything in it.
A build without targets brings every stale dataset up to date.

## Pointers

A snapshot becomes visible through a pointer.
Each environment has one pointer per dataset, and the pointer names the current snapshot of that dataset.
When a step builds and all checks of its datasets pass, the pointers move to the new snapshots. If a check with the severity `error` fails, the pointers stay where they are, and the transforms that read the datasets keep the last good data.

The datasets of one step are published together or not at all. If a check fails on one part of a `split` transform, the pointer of no part moves.

An external dataset that a transform writes follows the same order: its snapshot is stored and checked first, and only then written to the connection.

Because pointers are separate from snapshots, the following operations copy no data:

- Creating a branch. The new environment starts with the pointers of the environment that it comes from.
- Building a branch that changes one transform. Every dataset that doesn't come from it reuses the snapshot that `prod` already has.
- Rolling a model back. The pointer moves to an earlier version.

A table can't be rolled back by moving its pointer, because the next build would move it forward again. See [Go back to an older snapshot](../operate/compare-data.md#go-back-to-an-older-snapshot).

## What belongs to what

| Belongs to a dataset | Belongs to a step |
| --- | --- |
| Snapshots and pointers | The fingerprint |
| Checks and their results | The record of a run: state, attempts, and duration |
| Approvals | The log |

## What a build skips

A build with no targets brings every stale dataset up to date, with two exceptions:

- A transform with `rebuild: explicit` runs only when you name it, or one of its outputs, as a target.
- A transform that trains a model, such as `train` or `train_clusters`, runs only when you name it, or its model, as a target, unless you set `rebuild: auto`.

In both cases, the transform still runs if one of its datasets has no snapshot at all and another target needs it.

## Deterministic builds

A build must give the same result each time, so an expression can't call functions such as `NOW()`, `RANDOM()`, or `CURRENT_DATE`.
Use `${run.date}` instead. It's the logical date of the run: today by default, or the date that you set when you start a build.

## Retention

Snapshots take space, so a daily collector deletes the ones that nothing uses.
It always keeps the snapshots that an environment points at, the snapshots of running builds, and the training data of current models.
Of the rest, it keeps the newest five per dataset and environment, and everything younger than seven days.

To change both numbers for a project, go to **Settings** > **General** and edit the fields under **Snapshot retention**.

The number of rows and the statistics of the last 100 builds stay for longer than their snapshots. The [`usual` check](../reference/checks.md#usual) learns from them.

## Related pages

- See [Plan and run a build](../operate/builds.mdx) to start a build in the Studio.
- See [Branches and environments](environments.md) for how environments share snapshots.
- See [Check your data](../build/checks.md) for the checks that guard a pointer.
