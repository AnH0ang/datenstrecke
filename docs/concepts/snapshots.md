---
title: "Snapshots and builds"
description: "Every result is an immutable snapshot with a fingerprint. Learn how a build decides what to run and what to reuse."
---

When a node runs, it writes a snapshot: an immutable copy of its output.
The engine identifies each snapshot by a fingerprint, which is a hash of everything that the output was made from.
Two nodes with the same fingerprint have the same output, so the engine computes it once and reuses it everywhere.

## What goes into a fingerprint

The fingerprint of a node covers the following parts:

| Part | Changes when |
| --- | --- |
| Definition | You edit a field of the node that decides its output. |
| Variables | The value of a parameter or of `${run.date}` that the node uses changes. |
| Inputs | An upstream node gets a new fingerprint. |
| Source | The files behind a `source` node change, or the refresh interval of a database source passes. |
| Code | The Python module of a `python` node, or a project module that it imports, changes. |
| Dependencies | The lockfile changes. This part applies to `python` nodes. |

Fields that don't change the data, such as `description` and `checks`, aren't part of the fingerprint.

For files, the source part comes from the size and the modification time or ETag of each file, so the engine notices new data without reading it.

## The plan

A build starts with a plan.
The plan lists every node that the targets need and gives each one an action and a reason. Nothing runs until you start the build.

![The plan dialog in the Studio with one row for each node: its name, the action, the reason, and the usual duration](../images/build-plan.png)

| Action | Meaning |
| --- | --- |
| `build` | The node runs and writes a new snapshot. |
| `reuse` | A snapshot with this fingerprint exists. The engine points to it and computes nothing. |
| `keep` | The node is rebuilt only on request and already has a snapshot, so it stays as it is. |
| `inline` | The node stores no snapshot. Its logic runs inside the nodes that read it. |

The reason says what changed, in words such as the following:

- `never built`
- `definition changed`
- `train_start changed to 2026-01-01`
- `source changed`
- `code changed`
- `upstream rebuilt: features`

To see the plan on the command line, run `datenstrecke plan`.

## Pointers

A snapshot becomes visible through a pointer.
Each environment has one pointer per node, and the pointer names the current snapshot of that node.
When a node builds and all of its checks pass, the pointer moves to the new snapshot. If a check with the severity `error` fails, the pointer stays where it is, and the nodes that read the output keep the last good data.

Because pointers are separate from snapshots, the following operations copy no data:

- Creating a branch. The new environment starts with the pointers of the environment that it comes from.
- Building a branch that changes one node. Every other node reuses the snapshot that `prod` already has.
- Rolling a model back. The pointer moves to an earlier version.

## What a build skips

A build with no targets brings every stale node up to date, with two exceptions:

- A node with `rebuild: explicit` runs only when you name it as a target.
- A `train` node runs only when you name it as a target, unless you set `rebuild: auto`.

In both cases, the node still builds if it has no snapshot at all and another target needs it.

## Deterministic builds

A build must give the same result each time, so an expression can't call functions such as `NOW()`, `RANDOM()`, or `CURRENT_DATE`.
Use `${run.date}` instead. It's the logical date of the run: today by default, or the date that you set when you start a build.

## Retention

Snapshots take space, so a daily collector deletes the ones that nothing uses.
It always keeps the snapshots that an environment points at, the snapshots of running builds, and the training data of current models.
Of the rest, it keeps the newest five per node and environment, and everything younger than seven days.

To change both numbers for a project, go to **Settings** > **General** and edit the fields under **Snapshot retention**.

## Related pages

- See [Plan and run a build](../operate/builds.md) to start a build in the Studio.
- See [Branches and environments](environments.md) for how environments share snapshots.
- See [Check your data](../build/checks.md) for the checks that guard a pointer.
