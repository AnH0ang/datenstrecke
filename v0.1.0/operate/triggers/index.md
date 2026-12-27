A trigger starts a build of `prod` on a schedule. It names the datasets to build, and datenstrecke brings everything that they need up to date as well. Triggers are part of the manifest, so a schedule is reviewed and published like any other change.

[![The Triggers page with two triggers, weekly\_scores and monthly\_retrain, their schedules, the datasets that they build, and their next runs](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/triggers.png>)](<https://anh0ang.github.io/datenstrecke/v0.1.0/images/triggers.png>)

## Create a trigger in the Studio

1. Switch to a branch.
2. Click **Triggers** in the sidebar, and then click **New trigger**.
3. Enter a name.
4. Choose a schedule: click **hourly**, **daily**, **weekly**, or **monthly**, or enter a cron expression with five fields.

   The dialog shows the schedule in words, such as "At 05:00, only on Monday".
5. Choose a time zone.
6. Choose one or more datasets to build.
7. Click **Save to the branch**.
8. [Publish the branch](<https://anh0ang.github.io/datenstrecke/v0.1.0/operate/publish/index.md>).

The trigger starts to run in `prod` once the branch is published.

## Define a trigger in the manifest

Triggers live under `triggers` in `datenstrecke.yaml`:

datenstrecke.yaml

```yaml
triggers:
  weekly_scores:
    cron: "0 5 * * 1"
    timezone: Europe/Berlin
    build: [churn_scores]
  monthly_retrain:
    cron: "0 3 1 * *"
    timezone: Europe/Berlin
    build: [churn_model]
    params:
      train_start: 2026-01-01
```

| Field | Description |
| --- | --- |
| `cron` | Five fields: minute, hour, day of the month, month, and day of the week. |
| `timezone` | The time zone of the schedule, such as `Europe/Berlin`. The default is `UTC`. |
| `build` | The datasets to build. The name of a transform also works and stands for its outputs. |
| `params` | Optional values for the [parameters](<https://anh0ang.github.io/datenstrecke/v0.1.0/build/parameters/index.md>) of the project. |

## What a triggered build does

A triggered build behaves like a build that a person starts, with the following differences:

- **It builds `prod`.** Triggers never build a branch.
- **It skips what is current.** If nothing is stale, the trigger does nothing and records no run.
- **It retrains a model only when the model is named.** The `weekly_scores` trigger in the example scores with the current model. The `monthly_retrain` trigger names `churn_model`, so it trains a new version.
- **It runs as a service account.** The run belongs to the built-in `trigger` account of the project, not to the person who wrote the trigger.
- **Its date is the scheduled date.** `${run.date}` is the day on which the trigger fired.

On the **Runs** page, choose **Started by a trigger** to see these runs.

## Pause, resume, or run a trigger

On the **Triggers** page, do one of the following:

- To pause or resume a trigger, click the switch in its **Active** column. Pausing takes effect at once, without publishing.
- To start a trigger now, click **Actions** in its row, and then click **Run now**.

You need the `trigger:write` scope. The preset `operator` role has it.

## Change or delete a trigger

To change a trigger, click **Actions** in its row, click **Edit**, and save the change to your branch. To delete one, click **Actions**, and then click **Delete**.

A change takes effect when you publish the branch. Until then, the trigger goes on running in `prod` as it was.

## Related pages

- See the [manifest reference](<https://anh0ang.github.io/datenstrecke/v0.1.0/reference/manifest/index.md#triggers>) for the fields of a trigger.
- See [Send notifications](<https://anh0ang.github.io/datenstrecke/v0.1.0/operate/notifications/index.md>) to hear about a triggered build that fails.
- See [Train a model](<https://anh0ang.github.io/datenstrecke/v0.1.0/models/train/index.md#when-a-model-is-retrained>) for when a model is retrained.
