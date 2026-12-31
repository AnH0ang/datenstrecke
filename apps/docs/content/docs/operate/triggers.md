---
title: "Start builds with triggers"
description: "Define a trigger that builds datasets in prod on a schedule, when data has changed, after another trigger, or by a call from outside."
---

A trigger starts a build of `prod` without a person: on a schedule, when data has changed, after another trigger, or when a program calls it.
It names the datasets to build, and datenstrecke brings everything that they need up to date as well.
Triggers are part of the manifest, so a trigger is reviewed and published like any other change.

![The Triggers page of the bike share example with eight triggers: four on a schedule, two on new data, one after another trigger, and one on a call. Each one has a switch, and the active ones show when they run next](../images/triggers.png)

## Create a trigger in the Studio

1. Switch to a branch.
1. Click **Triggers** in the sidebar, and then click **New trigger**.
1. Enter a name.
1. Choose what starts it: **On a schedule**, **On new data**, **After a trigger**, or **On a call**. Then fill in what belongs to it. The sections below describe each one.
1. Choose a time zone. It also decides which day `${run.date}` is.
1. Choose one or more datasets to build.
1. To give values to [parameters](../build/parameters.md) of the project, open **Parameters**. An empty field keeps the value of `prod`.
1. Click **Save to the branch**.
1. [Publish the branch](publish.md).

The trigger starts to work in `prod` once the branch is published.

A new project can have triggers already, because it was made from an example, from a Git repository, or as a copy. They are paused, so that nothing runs before you want it to. [Resume](#pause-resume-or-run-a-trigger) the ones that you need.

## Define a trigger in the manifest

Triggers live under `triggers` in `datenstrecke.yaml`. Each one has exactly one of the fields `cron`, `watch`, `after`, and `webhook`:

```yaml title="datenstrecke.yaml"
triggers:
  weekly_scores:
    cron: "0 5 * * 1" # (1)
    timezone: Europe/Berlin
    build: [churn_scores]
  monthly_retrain:
    cron: "0 3 1 * *" # (2)
    timezone: Europe/Berlin
    build: [churn_model] # (3)
    params:
      train_start: 2026-01-01
  new_customers:
    watch:
      datasets: [customers]
      every: 10m
    build: [churn_scores]
  report:
    after: weekly_scores
    build: [churn_report]
  export_done:
    webhook: true
    build: [churn_scores]
```

1.  At 05:00 on every Monday.
2.  At 03:00 on the first day of every month.
3.  Naming the model trains a new version. The build of `churn_scores` uses the current one.

See the [manifest reference](../reference/manifest.md#triggers) for every field.

## On a schedule

A schedule is a cron expression with five fields: minute, hour, day of the month, month, and day of the week.
In the Studio, click **hourly**, **daily**, **weekly**, or **monthly**, or enter an expression. The dialog shows it in words, such as "At 05:00, only on Monday".

If the files on `main` have an error at that time, no run starts. The Triggers page then says what is wrong, and the trigger tries again at its next time.

## On new data

A trigger with `watch` looks at data in an interval, and starts when the data is different from the last time.

For files, Delta tables, and Iceberg tables, name the datasets that the project reads:

```yaml
watch:
  datasets: [orders, customers]
  every: 5m
```

| Data | Has changed when |
| --- | --- |
| Files | The size, the modification time, or the ETag of a file is different, or a pattern such as `orders/*.parquet` matches other files. |
| A Delta table | It has a new version. |
| An Iceberg table | It has a new snapshot, or other columns. |
| A [dataset of another project](share-data.md) | It has a new snapshot in `prod` of that project. |
| A file with an address, from a `rest` connection | The server says so in the header `ETag` or `Last-Modified`. The dataset needs `refresh: always`, which is the default. |

Other data of a web service, Google Sheets, and HubSpot can't be watched, because nobody knows whether it has changed without asking for all of it. Start such a trigger on a schedule.

A database doesn't tell when a table has changed. Give a connection and a query instead, and the trigger compares the result:

```yaml
watch:
  connection: warehouse
  query: SELECT MAX(updated_at) FROM orders
  every: 10m
```

The query can return up to 1,000 rows. Keep it cheap, because it runs at every look.

:::note

The query only decides when a build starts. Whether the build then reads a table again depends on the `refresh` field of its dataset. Set it to `always`, or the build can find that nothing is stale. See [Read from a connection](../reference/datasets.md#read-from-a-connection).

:::

A look works as follows:

- **The first look only remembers.** After you publish a trigger, or change what it watches, the first look finds out how the data is. Only a later change starts a build.
- **Files must settle.** When files look different, the trigger looks again a minute later, and starts only once both looks see the same. So a file that is still being written doesn't start a build too early, and files that change every minute start none. For Delta tables, Iceberg tables, and queries, one look is enough, because only finished changes show up there.
- **A missing file starts nothing.** The trigger waits until the file is there again.
- **One change starts one build.** If that build fails, the trigger waits for the next change. To build again before that, use **Run now**.
- **It leaves no trace.** A look that finds nothing new records no run. The Triggers page shows when the last look was, and why it failed if it did.

The shortest interval is one minute. Each look starts a short process on a worker of the `default` pool, so don't look more often than you need to.

## After another trigger

A trigger with `after` starts when a run of the named trigger has succeeded:

```yaml
report:
  after: weekly_scores
  build: [churn_report]
```

A run that failed, that was cancelled, or that a person started with **Run now** starts nothing after it. The same goes for a trigger that had nothing to build.
Several triggers can come after the same one. A circle of triggers is an error.

## By a call from outside

A trigger with `webhook: true` starts when a program calls its address, such as the job that has just written a file.
The address contains a secret, so the caller needs no token and no account.

To make the address, you need the `trigger:write` scope:

1. Publish the trigger.
1. On the **Triggers** page, click **Actions** in its row, and then click **Address**.
1. Click **Make an address**.
1. Copy the address. The Studio shows it only once. The server stores its secret as a hash.

Send a `POST` request to it:

```bash
curl --request POST \
  --header "Content-Type: application/json" \
  --data '{"params": {"train_start": "2026-01-01"}}' \
  "https://datenstrecke.example.com/api/v1/webhooks/01a2b2a0-4649-72b8-acea-517a6fcb6940/SECRET"
```

The body is optional. Its `params` set parameters of the project for this run, and win over the `params` of the trigger. Everything else in the body is ignored, so a service that sends a body of its own can call the address too.

The answer holds the ID of the run. A call that starts nothing answers with an error:

| Status code | `code` | Meaning |
| --- | --- | --- |
| 400 | `trigger_busy` | A run of the trigger is still going. Call again later. |
| 400 | `trigger_paused` | The trigger is paused. |
| 400 | `invalid_request` | The project has no such parameter, or the value doesn't fit its type. |
| 404 | `not_found` | The address is wrong, or it was taken back. |
| 429 | `throttled` | More than 60 calls in a minute came from the same client. |

Whoever has the address can start this trigger and choose the values of the parameters, and nothing else.
If an address gets into the wrong hands, open **Address** again and click **Make a new address**, which ends the old one, or **Take it back**. An address also ends when the trigger is no longer in the manifest on `main`.
Each call is in the [audit log](../self-hosting/access.md), under the `trigger` account of the project.

## What a triggered build does

A triggered build behaves like a build that a person starts, with the following differences:

- **It builds `prod`.** Triggers never build a branch.
- **It skips what is current.** If nothing is stale, the trigger does nothing and records no run.
- **It never overlaps with itself.** While a run of a trigger is still going, the trigger starts no other one.
- **It retrains a model only when the model is named.** The `weekly_scores` trigger in the example scores with the current model. The `monthly_retrain` trigger names `churn_model`, so it trains a new version.
- **It runs as a service account.** The run belongs to the built-in `trigger` account of the project, not to the person who wrote the trigger.
- **Its date is the day on which the trigger fired**, in the time zone of the trigger. For a schedule, that is the scheduled day. Use it as `${run.date}`.

On the **Runs** page, choose **Started by a trigger** to see these runs.

## Pause, resume, or run a trigger

On the **Triggers** page, do one of the following:

- To pause or resume a trigger, click the switch in its **Active** column. Pausing takes effect at once, without publishing. A paused trigger also refuses calls and doesn't follow other triggers.
- To start a trigger now, click **Actions** in its row, and then click **Run now**.

To pause and resume, you need the `trigger:write` scope. The preset `operator` role has it.

## Change or delete a trigger

To change a trigger, click **Actions** in its row, click **Edit**, and save the change to your branch.
To delete one, click **Actions**, and then click **Delete**.

A change takes effect when you publish the branch. Until then, the trigger goes on running in `prod` as it was.

## Related pages

- See the [manifest reference](../reference/manifest.md#triggers) for the fields of a trigger.
- See [Send notifications](notifications.md) to hear about a triggered build that fails, and about a trigger that didn't run.
- See [Train a model](../models/train.md#when-a-model-is-retrained) for when a model is retrained.
