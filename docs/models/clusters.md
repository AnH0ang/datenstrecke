---
title: "Find clusters"
description: "Let a train_clusters transform find groups of similar rows, choose how many there are, see what sets each one apart, and give them names."
---

Sometimes nobody knows the groups that are in the data yet: kinds of customers, trips, or tickets.
A `train_clusters` transform finds groups of rows that are similar to each other and unlike the rest. It needs no target. The result is a model like any other, with versions and checks, and a `predict` transform says to which cluster a new row belongs.

## Add a train_clusters transform

```yaml title="flows/patterns.yaml"
transforms:
  find_kinds:
    type: train_clusters
    inputs: {data: trip_shapes}
    outputs: {model: trip_kinds_model}
    exclude: [trip_id, started_at] # (1)!
    algorithm: kmeans
    clusters: [3, 8] # (2)!

  sort_trips:
    type: predict
    inputs: {model: trip_kinds_model, data: trip_shapes}
    outputs: {data: trip_kinds}
```

1.  Every column that is left takes part. Leave out what only says which row it is.
2.  Every number from 3 to 8 is tried, and the best one is kept.

In the Studio, click the plus on a dataset and choose **train_clusters** under **Models**.

| Field | Description |
| --- | --- |
| `algorithm` | [How groups are found](#choose-an-algorithm). The default is `kmeans`. |
| `clusters` | [How many there are](#choose-the-number-of-clusters): a number, or a range. The default is `[2, 10]`. |
| `names` | [What they are called](#name-the-clusters). |
| `features`, `exclude`, `prepare` | The columns, and [how they become numbers](#choose-the-columns-with-care). |
| `params` | Arguments for the algorithm, such as `covariance_type`. |
| `seed` | The random seed. The default is `0`. |

## Choose the columns with care

With a target, a model finds out by itself which columns matter. Without one, every column counts the same, so the columns decide what the clusters mean:

- Name the columns that describe what you want to compare, and leave out the others.
- Numbers are brought to the same scale. Otherwise, a price in cents would count more than an age.
- A category gets a column for each frequent value. To let it count as much as one number, set `encode: ordinal` or `encode: frequency` in [`prepare`](features.md#set-up-single-columns). `target` and `native` need a target or boosted trees, so they aren't available here.
- Of a date, the clusters see the year, the month, and the weekday. If that isn't what you're after, leave the date out.

## Choose an algorithm

| Name | Finds | Says how sure it is |
| --- | --- | --- |
| `kmeans` | Round groups of a similar width, each around its middle. It's fast, and a good start. | No |
| `gaussian_mixture` | Groups of any size and stretch, which can overlap. | Yes, in the column `probability` |
| `bayesian_mixture` | The same, but it finds the number of groups by itself. | Yes, in the column `probability` |

## Choose the number of clusters

With a range such as `[3, 8]`, each number is tried, and the one with the best silhouette is kept. With a number, you get exactly as many.

A `bayesian_mixture` tries nothing. It starts with the largest number and drops the clusters that hold less than 1% of the rows.

The silhouette says how much closer a row is to its own cluster than to the next one. It goes from -1 to 1:

| Silhouette | Meaning |
| --- | --- |
| Near 1 | The clusters lie far apart. |
| Near 0 | The clusters touch each other, so many rows could be in either one. |
| Below 0 | Most rows would fit another cluster better. |

It's measured on up to 5,000 rows. The best silhouette isn't always the most useful division: when two clusters are too coarse for you, set the number yourself.

## Read the page of a clustering

The page of the model opens with the **Clusters** tab:

![The Clusters tab of trip_kinds_model: a list of six clusters with their size and what sets each one apart, a map of the rows, and the silhouettes](../images/model-clusters.png)

- **The list** shows the size of each cluster and what sets it apart. `minutes 51.8 else 17.4` means that its trips take 51.8 minutes on average, and all others 17.4. Click a cluster to single it out in the pictures below.
- **Map** shows up to 1,000 rows. Rows that are alike lie close together. A flat map can't show every difference, and the line above it says how much it does.
- **Silhouettes** shows the rows of each cluster from the best one to the worst. A wide shape is a clear cluster. What lies left of zero would fit another cluster better.
- **Profile** compares the clusters column by column. A cell shows the average of a number, or how often a category has that value. The further it is from the other clusters, the more color it has.
- **How many clusters** shows the silhouette of each number that was tried.

The **What if** tab says which cluster a row belongs to, why, and [what would have to change](explain.md) for another one.

There's no truth to measure a clustering by, so an `evaluate` transform refuses it. Use a [`metric` check](../reference/checks.md#metric) to guard it. The metrics are `silhouette` and `clusters`:

```yaml
trip_kinds_model:
  checks:
    - metric: {name: silhouette, min: 0.3}
```

## Name the clusters

The largest cluster is `Cluster 1`, the next one `Cluster 2`, and so on. Once you know what they are, name them:

1. On the **Clusters** tab, click **Name them**. You need a branch that you can edit.
2. Enter the names, and click **Set in the flow**. A cluster without a name keeps its number.
3. Save the flow, and train the model again.

The names are part of the transform:

```yaml
find_kinds:
  type: train_clusters
  inputs: {data: trip_shapes}
  outputs: {model: trip_kinds_model}
  clusters: [3, 8]
  names:
    1: Evening commute
    2: Morning commute
    6: Long ride
```

!!! warning

    A name belongs to a number, and the numbers go by size. When a model learns from other rows, two clusters of a similar size can swap places. Look at the page before you promote a new version. If there are fewer clusters than names, the version warns you.

## What a prediction adds

| Column | Holds |
| --- | --- |
| `prediction` | The name of the cluster, as a string |
| `probability` | How sure the model is of it. Only with a mixture |

With [`reasons`](evaluate-and-score.md#add-the-reasons-of-each-prediction), each row also says which values put it there.

## Related pages

- See [Find anomalies](anomalies.md) for the rows that fit nowhere.
- See [Manage model versions](versions.md) to compare versions and to promote one.
- See the [transform reference](../reference/transforms.md#train_clusters) for every field.
