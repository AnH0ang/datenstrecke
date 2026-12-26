---
title: "Manifest"
description: "Every field of datenstrecke.yaml: the project, its parameters, environment overrides, triggers, and the notification rule."
---

The manifest is the file `datenstrecke.yaml` in the root of a project.
It names the project and holds the settings that belong in git: parameters, triggers, and the notification rule.
A field that the manifest doesn't know is an error.

```yaml title="datenstrecke.yaml"
version: 1
project: churn
description: Weekly churn scores for the retention team.

params:
  train_start:
    type: date
    default: 2025-01-01
    description: First day of the training window.

environments:
  dev:
    params:
      train_start: 2026-01-01

triggers:
  weekly_scores:
    cron: "0 5 * * 1"
    timezone: Europe/Berlin
    build: [scores_export]

notify:
  when: [run_failed, check_failed]
  to: [ml-alerts]
```

## Top-level fields

| Field | Required | Description |
| --- | --- | --- |
| `version` | Yes | The format version of the project files. The only valid value is `1`. |
| `project` | Yes | The key of the project. Lowercase letters, digits, `-`, and `_`, starting with a letter. |
| `description` | No | What the project is for. The list of projects shows it. |
| `params` | No | The parameters of the project, by name. |
| `environments` | No | Overrides for `prod` and for `dev`. |
| `triggers` | No | Schedules that build nodes in `prod`, by name. |
| `notify` | No | When to send notifications, and to which channels. |

## params

Each entry defines one parameter. Its key is the name that expressions use as `${params.NAME}`.

| Field | Required | Description |
| --- | --- | --- |
| `type` | Yes | One of `string`, `int`, `float`, `bool`, `date`, or `datetime`. |
| `default` | Yes | The value when nothing overrides it. It must fit the type. |
| `description` | No | What the value means. The Studio shows it next to the field. |

Write a `date` as `2026-01-01` and a `datetime` as `2026-01-01T06:00:00`.

## environments

The `environments` field has up to two keys: `prod`, and `dev`, which stands for every branch.
Each one has a `params` field that maps parameter names to values:

```yaml
environments:
  prod:
    params:
      sample_rows: 1000000
  dev:
    params:
      sample_rows: 10000
```

The value of a parameter for a build is the default, then the override of the environment, then what the caller of the build gives.

## triggers

Each entry defines one trigger. See [Run builds on a schedule](../operate/triggers.md).

| Field | Required | Default | Description |
| --- | --- | --- | --- |
| `cron` | Yes | | Five fields: minute, hour, day of the month, month, and day of the week. |
| `timezone` | No | `UTC` | An IANA time zone name, such as `Europe/Berlin`. |
| `build` | Yes | | A list of at least one node to build. |
| `params` | No | | Parameter values for the builds of this trigger. |

The check reports a trigger that names a node that doesn't exist.

## notify

See [Send notifications](../operate/notifications.md).

| Field | Required | Description |
| --- | --- | --- |
| `when` | Yes | A list of events: `run_failed`, `run_succeeded`, `check_failed`, and `approval_waiting`. |
| `to` | Yes | A list of channel names. The channels are configured on the server. |

## Related pages

- See [Use parameters](../build/parameters.md) for how parameters are used.
- See [Projects](../concepts/projects.md) for the other files of a project.
