---
title: "Approve a snapshot"
description: "Let a person decide whether a new snapshot becomes current in prod, and approve or reject it in the inbox."
---

Some data shouldn't change without a person looking at it, such as scores that go to customers.
An `approval` check holds a new snapshot until somebody approves it. Until then, the environment keeps the snapshot that it had.

## Ask for an approval

Add an `approval` check to the dataset and name the environment in which a person decides:

```yaml title="flows/model.yaml"
datasets:
  churn_scores:
    connection: warehouse
    path: ml/churn_scores.parquet
    checks:
      - approval: prod
```

In the Studio, select the dataset, go to its checks in the inspector, click **Add check**, and choose **Approval**.

The check asks only in the named environment. A build of the same dataset on a branch passes the check without a question.

## What happens during a build

When a build of `prod` reaches the transform that writes the dataset, the following happens:

1. The transform runs, the snapshot is stored, and the other checks of the dataset run.
1. The step enters the `waiting` state. The pointer of `prod` doesn't move, and an external dataset isn't written to its connection yet.
1. The transforms that read the dataset wait as well. The run stays active, and its page shows **Waiting for approval**.
1. A person approves or rejects the snapshot.

| Decision | Effect |
| --- | --- |
| **Approve** | The snapshot becomes current in `prod`. An external dataset is written to its connection. The run goes on with the transforms that read the dataset. |
| **Reject** | The step fails with the name of the person and the comment. The transforms that read the dataset are skipped, and `prod` keeps its old snapshot. |

In the example, the file `ml/churn_scores.parquet` in the `warehouse` connection changes only after the approval.

If the run is cancelled first, the request expires.

## Decide in the inbox

The **Inbox** shows the approvals and the [reviews](publish.md#ask-for-a-review) that wait for you, and the failed runs of `prod`, across all projects that you can see. A badge in the sidebar counts the open items. It leaves out a failure that [somebody else looks after](builds.mdx#say-who-looks-after-it).

1. Click **Inbox** in the sidebar.
1. Optional: To look at the run and the new snapshot first, click **Open the run**.
1. Optional: Enter a comment.
1. Click **Approve** or **Reject**.

![The Inbox with one card: a dataset waits for an approval in the churn project, with a comment field and the buttons Approve and Reject](../images/inbox.png)

The page of the run shows the same request next to the waiting step.

![The page of a running prod build in which a step waits for an approval](../images/run-approval.png)

You need the `run:approve` scope in the environment. The preset `operator` role has it. Every decision is recorded in the [audit log](../manage/audit-log.md).

## Let somebody else decide

By default, whoever starts a build can also approve what waits in it. To prevent that, turn on **Approving a snapshot** under **Settings** > **Branches** > **A second person**, and publish the branch:

```yaml title="datenstrecke.yaml"
review:
  approval: true
```

The person who started the run then sees the request in the inbox and can't decide it. A service account can't decide it either.

If a service account started the run, the person who made its token can't decide. If the token is older than the record of who made it, nobody can: make a new token, and start the run again.

A run that a [trigger](triggers.md) started belongs to nobody, because the built-in `trigger` account has no person behind it. So every person with the scope can decide. That also holds for a [call from outside](triggers.md#by-a-call-from-outside): nobody knows who has called, so whoever has the address can start a build and approve it.

The setting on `main` counts, so a branch can't turn it off for its own builds. No role is exempt from it. If you are the only person who can approve, turn the setting off again, which takes a publish.

## Get notified

To hear about a waiting approval without watching the inbox, add the event **An approval waits** to a notification rule of the project. See [Send notifications](notifications.md).

## Approve on the command line

A local build that reaches an approval reports the step as waiting, skips the transforms that read the dataset, and ends with exit code 1.
To approve the dataset as part of the build, name it:

```bash
datenstrecke build --env prod --approve churn_scores
```

## Related pages

- See [Check your data](../build/checks.md) for the other check types.
- See [Members and roles](../manage/members.md) to decide who can approve.
