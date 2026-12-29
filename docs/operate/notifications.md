---
title: "Send notifications"
description: "Send a message to Slack, Microsoft Teams, Discord, a webhook, or by email when a run fails, recovers, or takes too long in prod, or when a dataset gets too old."
---

A failed run should reach a person.
A project sends notifications about what happens in `prod` to channels that you set up: Slack, Microsoft Teams, Discord, a webhook, or email.
The channels are stored on the server. The rules that say when to use them are part of the manifest.

![The Notifications settings page with a Slack channel for operations, an email channel for the workshop, and two rules that say which events go to which channel](../images/notifications.png)

## Add a channel

1. Go to **Settings** > **Notifications**.
1. Click **Add channel**.
1. Enter a name, such as `ml-alerts`. The manifest refers to the channel by this name.
1. Choose a kind and enter where the messages go:

    | Kind | Goes to |
    | --- | --- |
    | **Slack** | The address of an incoming webhook of a Slack app. |
    | **Teams** | The address of a [workflow](#microsoft-teams) in Microsoft Teams. |
    | **Discord** | The address of a webhook, from the integrations of a Discord channel. |
    | **Webhook** | Any HTTP address. It receives a JSON document. |
    | **E-mail** | An email address. |

1. Click **Save**.
1. To check that the channel works, click its **Actions** button, and then click **Test**.

Whoever has the address of a webhook can post to it. The Studio stores the address encrypted and shows only its host.

!!! note

    Email channels need a mail server, which an administrator sets up with the [`SMTP_` variables](../self-hosting/configuration.md#email). Without one, the test of the channel shows an error.

### Microsoft Teams

Teams receives messages through a workflow. The older Office 365 connectors no longer work.

1. In Teams, open the **Workflows** app and create a workflow that posts to a channel when it receives a webhook request.
1. Copy the address that the workflow shows.
1. Enter it as the webhook address of a channel of the kind **Teams**.

The message arrives as an adaptive card.

## Choose when to send

A rule sends events to channels. A project can have several rules, such as one for the people on call and one for the team.

1. Switch to a branch.
1. On the same page, under **Rules**, click **Add rule**.
1. Select the events and the channels.
1. Click **Save to the branch**.
1. [Publish the branch](publish.md).

In the manifest, the rules look like this:

```yaml title="datenstrecke.yaml"
notify:
  - when: [run_failed, run_recovered, check_failed, trigger_missed]
    to: [on-call]
  - when: [approval_waiting, check_warned]
    to: [ml-alerts]
```

A single rule needs no list:

```yaml title="datenstrecke.yaml"
notify:
  when: [run_failed, check_failed]
  to: [ml-alerts]
```

If two rules send the same event to the same channel, the channel receives one message.

| Event in the Studio | Value in `when` | Sent when |
| --- | --- | --- |
| **A run fails** | `run_failed` | A step fails, or the run can't be planned. |
| **A run succeeds again** | `run_recovered` | A build succeeds that failed the last time. |
| **A run is slow** | `run_slow` | A run is still going after more than twice its usual time. |
| **A run succeeds** | `run_succeeded` | A run succeeds. |
| **A check fails** | `check_failed` | A run fails because of a check that blocks. |
| **A check warns** | `check_warned` | A check with `severity: warn` fails, or a bound `warn` is broken. The run goes on, so it can also send `run_succeeded`. |
| **An approval waits** | `approval_waiting` | A snapshot waits for an approval. |
| **A trigger is late** | `trigger_missed` | A trigger didn't run when it should have. |
| **A dataset is too old** | `dataset_outdated` | The snapshot of a dataset is older than its [highest age](#when-a-dataset-is-too-old), and once more when it's fresh again. |

Only events of `prod` are sent. A build on a branch never notifies a channel. The Studio tells the person who started it [when it ends](builds.md#start-a-build-in-the-studio).

If a rule names a channel that doesn't exist on the server, the page marks it, and no message is sent to it.

## What is told only once

A problem that goes on sends one message, and not one for each run:

- **A build that fails** sends `run_failed` or `check_failed` for its first failure. The runs after it are quiet until one succeeds, which sends `run_recovered`. The next failure is a new problem.
- **A check that warns** sends `check_warned` once. It's quiet until the check has passed again.
- **A slow run** sends `run_slow` once.
- **A trigger that doesn't run** sends `trigger_missed` once. It's quiet until the trigger has run again.
- **A dataset that is too old** sends one message, and a second one when it's fresh again. The same rule sends both.

So a trigger that fails every ten minutes sends one message, and a second one when it works again. Add `run_recovered` wherever you use `run_failed`, or nobody hears that the problem is over.

Runs belong to the same build when they build the same datasets with the same parameters. It doesn't matter who starts them: if you repair a trigger with **Run now**, that run ends the problem. So does somebody who builds the datasets in another way, because the trigger then finds nothing left to build.

Each channel is counted on its own. A channel that you add while something is broken hears about the next failure, and so does one that couldn't receive the first message.

## When a run counts as slow

datenstrecke knows how long each step took when `prod` built it the last time. A run is slow when it has been going for more than twice the sum of these times, and for at least ten minutes longer. The time in which it waited for an approval doesn't count.
A run with a step that `prod` has never built can't be compared, and sends nothing.

The message names the steps that are running. If none is, the run waits for a worker.

## When a trigger counts as late

A trigger with a schedule is late when it hasn't started ten minutes after its time. A trigger that [watches data](triggers.md#on-new-data) is late when it couldn't look for that long. The message names the reason if there is one, such as an error on `main`, a connection that can't be reached, or no worker in the `default` pool.

A paused trigger is never late, and neither is one whose last run is still going. A trigger that comes after another one is late when it couldn't be started.

The server looks for slow runs, late triggers, and old datasets every five minutes.

## When a dataset is too old

A dataset can say how old its snapshot in `prod` may get, with **Highest age** in the Studio or [`max_age`](../reference/datasets.md#highest-age) in the flow file:

```yaml title="flows/sales.yaml"
datasets:
  daily_sales:
    owner: Sales team
    max_age: 26h
```

The server compares it with the clock, so you also hear about a build that never started: a trigger that somebody paused, or one that nobody ever wrote.
The message names the dataset, its owner, the age of the snapshot, and the reason if the last build failed or waits for an approval. For a dataset that is built every night, `26h` leaves two hours for a late build.

The age counts from when the snapshot was built. A build that finds nothing new keeps the snapshot, so you also hear about a source that no longer delivers.
A dataset that `prod` has never built has no age, and sends nothing. The same goes for a dataset that is read in place, because it keeps no snapshot.

## What a message holds

Every message has a title, the ID of the run and who started it, each failed step with its error, and each check that warns.
It ends with a link to the run. The link starts with the [`DATENSTRECKE_HOST`](../self-hosting/configuration.md) of the installation.

A channel of the kind **Webhook** receives an HTTP POST request with a JSON body:

```json
{
  "title": "churn: a run failed in prod",
  "text": "Run 01a2b2a0-4649-72b8-acea-517a6fcb6940, started by trigger weekly_scores\nscore_customers: The model needs the columns recency_bucket",
  "link": "https://datenstrecke.example.com/projects/churn/runs/01a2b2a0-4649-72b8-acea-517a6fcb6940?env=prod",
  "event": "run_failed",
  "project": "churn",
  "run": "01a2b2a0-4649-72b8-acea-517a6fcb6940",
  "node": "",
  "trigger": "weekly_scores",
  "environment": "prod"
}
```

| Field | Holds |
| --- | --- |
| `event` | The value in `when`, as in the table above. When a dataset is fresh again, it's `dataset_fresh`. |
| `node` | For `approval_waiting`, the dataset that waits. For `dataset_outdated` and `dataset_fresh`, the dataset. Otherwise empty. |
| `trigger` | The trigger that started the run, or the one that is late. Empty for a run that a person started. |
| `run` | Empty when there is no run, such as for `trigger_missed`. |

Because the body names the event and the project, a webhook can also start something, such as a retraining when a drift check fails or warns.

## Send a report

An email channel can also get a [report with its numbers](reports.md#send-a-report-by-email) after each build that renewed its data. That needs no rule here, because the report itself names its channels.

## When a message doesn't arrive

A notification never fails a run.
If a message can't be delivered, the **Last message** column of the channel shows the error. Fix the address, and test the channel again.

## Related pages

- See the [manifest reference](../reference/manifest.md#notify) for the fields of a rule.
- See [Approve a snapshot](approvals.md) for the approval event.
- See [Start builds with triggers](triggers.md) for what a trigger does.
