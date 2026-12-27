---
title: "Look at datasets"
description: "Inspect the schema, the statistics, the rows, the checks, and the history of every dataset of a project."
---

Every data node that holds rows shows up on the **Datasets** page.
Use it to see what a build wrote, to find a column, and to check whether the data of an environment is current.

![The Datasets page with one row per dataset: its flow, its state, the result of its checks, its rows, its size, and its last build](../images/datasets.png)

## Find a dataset

The list shows the datasets of the environment that the branch switcher names.
To narrow it down, do one of the following:

- Enter a name, a part of a description, or a column name in the search field. The search also finds columns.
- Click **Stale** to see the datasets whose snapshot doesn't match their definition.
- Click **Failing checks** to see the datasets with a failed check.

The **State** column shows one of the following values:

| State | Meaning |
| --- | --- |
| **Current** | The snapshot matches the transform that writes the data node and what it reads. |
| **Stale** | Something changed. Point to the state to see the reason. |
| **Never built** | The data node has no snapshot in this environment. |
| **Read in place** | A data node that is read from files. The files are scanned where they are, so there's no snapshot. |

To bring everything up to date, click **Build all**.

## Inspect a dataset

Click the name of a dataset to open its page.

![The Overview tab of the features dataset: nine columns with type, share of nulls, distinct values, range, and a small histogram, next to the facts of the current snapshot](../images/dataset-overview.png)

| Tab | Shows |
| --- | --- |
| **Overview** | The schema with statistics for each column: nulls, distinct values, range, and distribution. The statistics are exact and come from all rows. The tab also shows the facts of the current snapshot and the results of its checks. |
| **Data** | The first 1,000 rows of the snapshot. Click a column header to sort the rows that are shown. |
| **Checks** | The checks of the data node with their latest results. For checks that judge single rows, **Show the rows** lists the rows that break the check. |
| **Snapshots** | The snapshots of the data node in this environment, with fingerprint, time, rows, and size. |
| **Lineage** | The data nodes that this dataset is made from and the data nodes that are made from it. |

![The Data tab of the features dataset, which shows the first rows of the snapshot in a table](../images/dataset-data.png)

## Do more with a dataset

The buttons at the top of the page start the following actions:

| Button | Action |
| --- | --- |
| **Open in a notebook** | Creates a notebook that loads the dataset, and opens it. See [Explore data in a notebook](../build/notebooks.md). |
| **Export** | Downloads the current snapshot as a Parquet file. |
| **Open in flow** | Shows the data node on the canvas. |
| **Build** | Plans a build of this dataset. |

## Who can see what

Looking at data needs more than looking at a flow, and the scopes reflect that:

| To | You need |
| --- | --- |
| See schemas, statistics, check results, and lineage | `dataset:read` |
| See rows | `dataset:preview` |
| Download a snapshot | `dataset:export` |

The preset `viewer` role sees everything except rows. Every preview and every export is recorded in the [audit log](../manage/audit-log.md).

## Related pages

- See [Check your data](../build/checks.md) to add checks to a dataset.
- See [Members and roles](../manage/members.md) to decide who can see rows.
