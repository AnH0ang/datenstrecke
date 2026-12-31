---
title: "Test a flow"
description: "Run one transform on a few rows of fixture data and compare the result with the rows that you expect."
---

A flow test runs one transform on rows that you provide and compares what it gives with the rows that you expect.
It needs no connection and no build, so it runs in seconds, on a laptop and in CI.

## Write a test

Tests live in YAML files in the `tests/` folder. Each entry is one test:

```yaml title="tests/features.yaml"
activity_counts_purchases:
  transform: summarize_activity
  inputs: {data: fixtures/events.csv}
  expect: {data: fixtures/activity.csv}

churn_rate_per_plan:
  transform: rate_by_plan
  inputs: {f: fixtures/features.csv}
  expect: {data: fixtures/churn_by_plan.csv}
```

| Field | Description |
| --- | --- |
| `transform` | The transform to run. |
| `inputs` | A fixture file for each input port of the transform. |
| `expect` | A fixture file for each output port that you want to compare, with the rows that the port should give. At least one. |

The keys of `inputs` and `expect` are ports, as in the transform itself. The test replaces the datasets behind the ports with the fixtures.
For a transform with several outputs, name each port that you want to compare:

```yaml title="tests/model.yaml"
split_keeps_every_customer:
  transform: split_customers
  inputs: {data: fixtures/features.csv}
  expect: {train: fixtures/train.csv, test: fixtures/test.csv}
```

Fixture paths are relative to the `tests/` folder and can't lead out of the project. A fixture can have any [file format](../reference/file-formats.md) that datenstrecke reads; CSV is the easiest to write by hand.

The test passes when the result and the expected rows are equal. The order of the rows doesn't matter, and the expected columns are read with the types of the result.

You can test the transforms that work on rows alone: `query`, the ones that are a single op such as `join`, `sql`, `python`, `split`, and `sync`. Parameters and `${run.date}` have their usual values, so set them with `--param` and `--date` when a test depends on them.

In the Studio, the assistant can [draft tests](assistant.mdx#draft-flow-tests-for-a-transform) for a transform. You see each one with its rows, and whether it passes, before it's saved.

## Run the tests

On the command line, run the tests of a project from its folder:

```bash
datenstrecke test
```

```text
  pass  activity_counts_purchases  (tests/features.yaml)
  pass  churn_rate_per_plan  (tests/features.yaml)
2 of 2 tests passed
```

The command exits with code 1 when a test fails, and prints the difference between the result and the expected rows.

In the Studio, go to **Files** and click **Run flow tests**.
The Studio also runs the tests when you review a branch: the **Changes** page shows the result under **Before publishing**. A branch with a failing test can't be published.

## Related pages

- See [Review and publish a branch](../operate/publish.md) for the other checks that run before publishing.
- See [Check your data](checks.md) for assertions that run on real data during a build.
