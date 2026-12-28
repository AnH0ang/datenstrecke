---
title: "Find anomalies"
description: "Let a train_anomalies transform learn what is usual, give each row a score, mark the ones that are unlike the others, and see why."
---

A broken sensor, a typing error, or a fraud looks different from everything else, and nobody has labeled it.
A `train_anomalies` transform learns what is usual in a dataset. A `predict` transform then gives each row a score, and marks the rows that are unlike the others.

A check on a single column finds a value that is too large. An anomaly can be a row whose values are all fine by themselves and don't belong together, such as a long trip at five in the morning.

## Add a train_anomalies transform

```yaml title="flows/patterns.yaml"
transforms:
  learn_usual:
    type: train_anomalies
    inputs: {data: trip_shapes}
    outputs: {model: odd_trips_model}
    features: [hour, weekend, minutes, rider]
    share: 0.005 # (1)!

  mark_trips:
    type: predict
    inputs: {model: odd_trips_model, data: trip_shapes}
    outputs: {data: trips_marked}
    reasons: 2 # (2)!
```

1.  Five trips of a thousand are expected to be odd.
2.  Adds the two values that make a row strange the most.

In the Studio, click the plus on a dataset and choose **train_anomalies** under **Models**.

| Field | Description |
| --- | --- |
| `share` | Which share of the rows is expected to be unusual, up to 0.5. The default is `0.01`. |
| `features`, `exclude`, `prepare` | The columns, and [how they become numbers](features.md#set-up-single-columns). The encodings `target` and `native` aren't available, because they need a target or boosted trees. |
| `params` | Arguments for the isolation forest, such as `n_estimators`. More trees give steadier scores. |
| `seed` | The random seed. The default is `0`. |

The transform fits an isolation forest. Its trees divide the rows at random until each one is alone. A row that is unlike the others is alone after a few divisions, so it gets a high score. Every column counts, so leave out identifiers and what you don't want to compare.

## Choose the share

`share` doesn't change the scores. It only decides from which score on a row is marked: with `0.01`, that's the strangest hundredth of the rows that the model learned from.

Take as many as somebody can look at. The limit is part of the version. When more of the new rows are strange, more of them are marked.

## What a prediction adds

| Column | Holds |
| --- | --- |
| `prediction` | Whether the row is an anomaly |
| `score` | How strange it is, from 0 to 1. Higher is stranger |

To look after the strangest rows first, sort by `score`. To be warned when suddenly many rows are odd, add a check to the scored dataset:

```yaml
trips_marked:
  checks:
    - share: {expr: prediction, max: 0.02}
```

## Read the page of the model

The page of the model opens with the **Anomalies** tab:

![The Anomalies tab of odd_trips_model: how many rows have which score, with a line from which on they are marked, and the strangest rows with what moved their score](../images/model-anomalies.png)

- **Scores** shows how many rows have which score. The rows right of the line are marked. If the line cuts through a hill, the marked rows are hardly stranger than the ones beside them, so try a smaller share.
- **The strangest rows** lists 50 rows that the version learned from, with their reasons. Click a row to see all of its values. **What if it were different?** opens it in the [what-if form](explain.md#try-a-row), which also finds the smallest change that would make it a usual row.

You need the `dataset:preview` scope to see rows. They come from the snapshot that the version learned from, so they are gone once [retention](../concepts/snapshots.md) has deleted it.

An `evaluate` transform refuses the model, because there's no truth to measure it by. A [`metric` check](../reference/checks.md#metric) can use the number of marked rows, `anomalies`, and their `share`.

## Related pages

- See [Find clusters](clusters.md) for the groups that the usual rows form.
- See [Evaluate and score](evaluate-and-score.md#score-rows) for what else a `predict` transform can do.
- See the [transform reference](../reference/transforms.md#train_anomalies) for every field.
