---
title: "Manifest"
description: "Every field of datenstrecke.yaml: the project, its parameters, environment overrides, triggers, and the notification rule."
---

The manifest is the file `datenstrecke.yaml` in the root of a project.
It names the project and holds the settings that belong in git: parameters, triggers, and the notification rule.
A field that the manifest doesn't know is an error.

```yaml title="datenstrecke.yaml"
version: 2 # (1)!
project: churn
description: Weekly churn scores for the retention team.

params:
  train_start: # (2)!
    type: date
    default: 2025-01-01
    description: First day of the training window.

environments:
  dev: # (3)!
    params:
      train_start: 2026-01-01

triggers:
  weekly_scores:
    cron: "0 5 * * 1" # (4)!
    timezone: Europe/Berlin
    build: [churn_scores]

notify:
  when: [run_failed, check_failed]
  to: [ml-alerts] # (5)!
```

1.  The version of the [file format](#format-version), not of your project.
2.  Expressions use it as `${params.train_start}`.
3.  Every branch, and a project on a laptop. `prod` keeps the default.
4.  At 05:00 on every Monday, in the time zone of the next line.
5.  The name of a [channel](../operate/notifications.md#add-a-channel) that is set up on the server.

## Top-level fields

| Field | Required | Description |
| --- | --- | --- |
| `version` | Yes | The format version of the project files. The only valid value is `2`. See [Format version](#format-version). |
| `project` | Yes | The key of the project. Lowercase letters, digits, `-`, and `_`, starting with a letter. |
| `description` | No | What the project is for. The list of projects shows it. |
| `params` | No | The parameters of the project, by name. |
| `environments` | No | Overrides for `prod` and for `dev`. |
| `triggers` | No | Schedules that build datasets in `prod`, by name. |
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
| `build` | Yes | | A list of at least one dataset to build. The name of a transform also works and stands for its outputs. |
| `params` | No | | Parameter values for the builds of this trigger. |

The check reports a trigger that names a dataset that doesn't exist.

## notify

See [Send notifications](../operate/notifications.md).

| Field | Required | Description |
| --- | --- | --- |
| `when` | Yes | A list of events: `run_failed`, `run_succeeded`, `check_failed`, `check_warned`, and `approval_waiting`. |
| `to` | Yes | A list of channel names. The channels are configured on the server. |

## Format version

The `version` field says which format the files of the project have. This version of datenstrecke reads format version 2, in which a flow file has the sections `datasets` and `transforms`.

Files of format version 1, in which a flow file has one section `nodes`, aren't migrated. The check reports them with the following error:

```text
error  datenstrecke.yaml:1: Format version 1 is not supported. Version 2 has `datasets` and `transforms` in the place of `nodes`
```

To bring such a project to version 2, set `version: 2` and rewrite the flow files and the tests by hand:

| In version 1 | In version 2 |
| --- | --- |
| The section `nodes` | The sections `datasets` and `transforms`. A node of the type `query`, `sql`, `python`, `split`, `train`, `predict`, or `evaluate` becomes a transform, and its result a dataset with a name of its own. |
| A node of the type `source` | A dataset with a `connection` that no transform writes. |
| A node of the type `sink` | A dataset with a `connection`, named in the `outputs` of the transform that makes the rows. `mode` and `keys` move to the dataset. To write a dataset that exists to another place, use a `sync` transform. |
| `input: orders` and `model: churn_model` | Entries of `inputs`, such as `inputs: {data: orders, model: churn_model}`. |
| A reference with an output, such as `split.train` | The name of the dataset that the `outputs` of the transform give to the port, such as `outputs: {train: churn_train}`. |
| `with` of a `join`, `join_asof`, or `concat` op names a node | `with` names an input port of the transform. |
| `validation: {input: NODE}` of a `train` node | The input `validation` of the `train` transform. |
| `checks` and `columns` of a node | `checks` and `columns` of the dataset. |
| `materialize: false` and `materialize: true` | `stored: false` and `stored: true` on the dataset. |
| A flow test with `node`, `inputs` by node, `expect`, and `output` | A flow test with `transform`, `inputs` by port, and `expect` by port. |

## Related pages

- See [Use parameters](../build/parameters.md) for how parameters are used.
- See [Projects](../concepts/projects.md) for the other files of a project.
