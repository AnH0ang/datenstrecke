---
title: "Approve a snapshot"
description: "Let a person decide whether a new snapshot becomes current in prod, and approve or reject it in the inbox."
---

Some data shouldn't change without a person looking at it, such as scores that go to customers.
An `approval` check holds a new snapshot until somebody approves it. Until then, the environment keeps the snapshot that it had.

## Ask for an approval

Add an `approval` check to the data node and name the environment in which a person decides:

```yaml title="flows/model.yaml"
data:
  churn_scores:
    connection: warehouse
    path: ml/churn_scores.parquet
    checks:
      - approval: prod
```

In the Studio, select the data node, go to its checks in the inspector, click **Add check**, and choose **Approval**.

The check asks only in the named environment. A build of the same data node on a branch passes the check without a question.

## What happens during a build

When a build of `prod` reaches the transform that writes the data node, the following happens:

1. The transform runs, the snapshot is stored, and the other checks of the data node run.
1. The step enters the `waiting` state. The pointer of `prod` doesn't move, and an external data node isn't written to its connection yet.
1. The transforms that read the data node wait as well. The run stays active, and its page shows **Waiting for approval**.
1. A person approves or rejects the snapshot.

| Decision | Effect |
| --- | --- |
| **Approve** | The snapshot becomes current in `prod`. An external data node is written to its connection. The run goes on with the transforms that read the data node. |
| **Reject** | The step fails with the name of the person and the comment. The transforms that read the data node are skipped, and `prod` keeps its old snapshot. |

In the example, the file `ml/churn_scores.parquet` in the `warehouse` connection changes only after the approval.

If the run is cancelled first, the request expires.

## Decide in the inbox

The **Inbox** shows the approvals that wait for you and the failed runs of `prod`, across all projects that you can see. A badge in the sidebar counts the open items.

1. Click **Inbox** in the sidebar.
1. Optional: To look at the run and the new snapshot first, click **Open the run**.
1. Optional: Enter a comment.
1. Click **Approve** or **Reject**.

![The Inbox with one card: a data node waits for an approval in the churn project, with a comment field and the buttons Approve and Reject](../images/inbox.png)

The page of the run shows the same request next to the waiting step.

![The page of a running prod build in which a step waits for an approval](../images/run-approval.png)

You need the `run:approve` scope in the environment. The preset `operator` role has it. Every decision is recorded in the [audit log](../manage/audit-log.md).

## Get notified

To hear about a waiting approval without watching the inbox, add the event **A snapshot waits for an approval** to the notification rule of the project. See [Send notifications](notifications.md).

## Approve on the command line

A local build that reaches an approval reports the step as waiting, skips the transforms that read the data node, and ends with exit code 1.
To approve the data node as part of the build, name it:

```bash
datenstrecke build --env prod --approve churn_scores
```

## Related pages

- See [Check your data](../build/checks.md) for the other check types.
- See [Members and roles](../manage/members.md) to decide who can approve.
