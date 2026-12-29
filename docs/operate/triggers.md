---
title: "Run builds on a schedule"
description: "Define a trigger that builds datasets in prod on a cron schedule, pause it, and start it by hand."
---

A trigger starts a build of `prod` on a schedule.
It names the datasets to build, and datenstrecke brings everything that they need up to date as well.
Triggers are part of the manifest, so a schedule is reviewed and published like any other change.

![The Triggers page with two triggers, weekly_scores and monthly_retrain, their schedules, the datasets that they build, and their next runs](../images/triggers.png)

## Create a trigger in the Studio

1. Switch to a branch.
1. Click **Triggers** in the sidebar, and then click **New trigger**.
1. Enter a name.
1. Choose a schedule: click **hourly**, **daily**, **weekly**, or **monthly**, or enter a cron expression with five fields.

    The dialog shows the schedule in words, such as "At 05:00, only on Monday".

1. Choose a time zone.
1. Choose one or more datasets to build.
1. Click **Save to the branch**.
1. [Publish the branch](publish.md).

The trigger starts to run in `prod` once the branch is published.

## Define a trigger in the manifest

Triggers live under `triggers` in `datenstrecke.yaml`:

```yaml title="datenstrecke.yaml"
triggers:
  weekly_scores:
    cron: "0 5 * * 1" # (1)!
    timezone: Europe/Berlin
    build: [churn_scores]
  monthly_retrain:
    cron: "0 3 1 * *" # (2)!
    timezone: Europe/Berlin
    build: [churn_model] # (3)!
    params:
      train_start: 2026-01-01
```

1.  At 05:00 on every Monday.
2.  At 03:00 on the first day of every month.
3.  Naming the model trains a new version. The build of `churn_scores` uses the current one.

| Field | Description |
| --- | --- |
| `cron` | Five fields: minute, hour, day of the month, month, and day of the week. |
| `timezone` | The time zone of the schedule, such as `Europe/Berlin`. The default is `UTC`. |
| `build` | The datasets to build. The name of a transform also works and stands for its outputs. |
| `params` | Optional values for the [parameters](../build/parameters.md) of the project. |

## What a triggered build does

A triggered build behaves like a build that a person starts, with the following differences:

- **It builds `prod`.** Triggers never build a branch.
- **It skips what is current.** If nothing is stale, the trigger does nothing and records no run.
- **It retrains a model only when the model is named.** The `weekly_scores` trigger in the example scores with the current model. The `monthly_retrain` trigger names `churn_model`, so it trains a new version.
- **It runs as a service account.** The run belongs to the built-in `trigger` account of the project, not to the person who wrote the trigger.
- **It never runs twice at the same time.** If the last build of the trigger still runs at the next scheduled time, the trigger skips that time.
- **Its date is the scheduled date.** `${run.date}` is the day on which the trigger fired, in UTC. A trigger at 00:30 in Berlin therefore has the date of the day before.

On the **Runs** page, choose **Started by a trigger** to see these runs.

## Pause, resume, or run a trigger

On the **Triggers** page, do one of the following:

- To pause or resume a trigger, click the switch in its **Active** column. Pausing takes effect at once, without publishing.
- To start a trigger now, click **Actions** in its row, and then click **Run now**.

You need the `trigger:write` scope. The preset `operator` role has it.

## Change or delete a trigger

To change a trigger, click **Actions** in its row, click **Edit**, and save the change to your branch.
To delete one, click **Actions**, and then click **Delete**.

A change takes effect when you publish the branch. Until then, the trigger goes on running in `prod` as it was.

## Related pages

- See the [manifest reference](../reference/manifest.md#triggers) for the fields of a trigger.
- See [Send notifications](notifications.md) to hear about a triggered build that fails.
- See [Train a model](../models/train.md#when-a-model-is-retrained) for when a model is retrained.
