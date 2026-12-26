---
title: "Test a flow"
description: "Run one node on a few rows of fixture data and compare the result with the rows that you expect."
---

A flow test runs one node on rows that you provide and compares the output with the rows that you expect.
It needs no connection and no build, so it runs in seconds, on a laptop and in CI.

## Write a test

Tests live in YAML files in the `tests/` folder. Each entry is one test:

```yaml title="tests/features.yaml"
activity_counts_purchases:
  node: activity
  inputs: {events: fixtures/events.csv}
  expect: fixtures/activity.csv

churn_rate_per_plan:
  node: churn_by_plan
  inputs: {features: fixtures/features.csv}
  expect: fixtures/churn_by_plan.csv
```

| Field | Description |
| --- | --- |
| `node` | The node to run. |
| `inputs` | A fixture file for each node that the tested node reads, by the name of the upstream node. |
| `expect` | A fixture file with the rows that the node should give. |
| `output` | The output to compare, for a node with several outputs, such as `train` for a `split` node. |

Fixture paths are relative to the `tests/` folder. A fixture can have any [file format](../reference/file-formats.md) that datenstrecke reads; CSV is the easiest to write by hand.

The test passes when the output and the expected rows are equal. The order of the rows doesn't matter, and the expected columns are read with the types of the output.

You can test the nodes that transform data without a model: `query`, `sql`, `python`, and `split`. Parameters and `${run.date}` have their usual values, so set them with `--param` and `--date` when a test depends on them.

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

The command exits with code 1 when a test fails, and prints the difference between the output and the expected rows.

In the Studio, go to **Files** and click **Run flow tests**.
The Studio also runs the tests when you review a branch: the **Changes** page shows the result under **Before publishing**.

## Related pages

- See [Review and publish a branch](../operate/publish.md) for the other checks that run before publishing.
- See [Check your data](checks.md) for assertions that run on real data during a build.
