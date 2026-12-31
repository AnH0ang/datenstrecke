---
title: "Compare data"
description: "See which rows, columns, and statistics are different between a branch and prod, or between two snapshots of a dataset."
---

A diff of a flow shows what somebody wrote, and not what it does to the data.
To see that, compare two snapshots of a dataset: the one of a branch with the one of `prod`, or any two of the same environment.

## Compare a branch with prod

1. Build the branch, so that it has data of its own.
1. Click **Changes** in the sidebar.

The **What changes in the data** section lists every table that holds something else on the branch than in `prod`, with the number of rows and the columns that are new, gone, or of another type.
A table with the badge **Stale** was built before the last change of the branch or of its sources. Build it again to compare what the branch gives now.

To see how many rows are different, click **Compare the rows**. The rows are read only then, one table after the other.
To see the details of a table, click it.

:::note

Branches can have their own [parameters](../build/parameters.md) and their own [connections](../manage/connections.md), for example to work with less data. The comparison shows such differences as well, although publishing the branch doesn't bring them to `prod`.

:::

## Compare two snapshots of a dataset

1. Open the dataset, and go to the **Snapshots** tab.
1. Click **Compare** next to a snapshot. An older snapshot is compared with the current one, and the current one with the snapshot before it.
1. To choose other snapshots, use the two lists at the top.

## Read the comparison

![The comparison of the features dataset between prod and first-steps: 4,870 changed rows and 130 that are the same, four columns with other values, and the rows with the old value in front of the new one](../images/data-comparison.png)

| Part | Shows |
| --- | --- |
| **Changed**, **Added**, **Removed**, **The same** | How many rows have other values, are new, are gone, or are the same. Click a number to see its rows. |
| **Columns** | For each column, in how many rows it has the same value, and the statistics of both snapshots. What is different comes first. Click a column to see only the rows in which it's different. |
| **Rows** | The rows that are different, 100 at a time. A value that changed has the old one in front of it. |

Two values are the same in the following cases:

- Both are missing.
- They are floating-point numbers that differ only from the twelfth digit on. The same sum can end differently from one build to the next, so this is noise. To allow larger differences, enter a number under **Decimal numbers may differ by**.
- The column has another type than before, and both types say the same, such as `1` and `1.0`. Lists and structs are compared only with their own type.

### Say what names a row

To find the same row in both snapshots, the comparison needs a key: one or more columns whose values name each row. It takes the first of the following:

1. The columns of a [`unique` check](../reference/checks.md#unique) of the dataset, unless it has a tolerance.
1. The `keys` of a dataset that is written with the mode `merge`.
1. The first column whose values never repeat, such as an id. Decimal numbers don't count, because they are measures.

To use other columns, click the key at the top and choose them. Without a key, the comparison shows the number of rows, the schema, and the statistics, and no rows.

Large tables are compared part by part, so they don't have to fit into memory. A comparison that takes longer than two minutes stops.

## Open an older snapshot

On the **Snapshots** tab of a dataset, click **Open**. The page then shows this snapshot in the place of the current one: its schema and statistics, its rows, its charts, and its correlations. **Export** downloads it.
The address of the page names the snapshot, so you can share it.

This changes nothing for anybody else. What reads the dataset goes on reading the current snapshot.

### Go back to an older snapshot

You can't make an older snapshot of a table the current one by hand. The next build goes by the definitions, finds that their snapshot is another one, and would bring that one back.

Change what the build goes by instead: on a branch, [revert the commit](publish.md#review-the-changes) that changed the data. The next build then finds the older snapshot with the same fingerprint and takes it without computing anything, as long as the sources are the same and the snapshot wasn't [deleted](../concepts/snapshots.md#retention).

A model is different, because it's built only on request. See [Promote or roll back a version](../models/versions.md#promote-or-roll-back-a-version).

## Who can compare

| To | You need |
| --- | --- |
| See the numbers of rows, the schema, and the statistics | `dataset:read` |
| See the rows | `dataset:preview` |
| Download an older snapshot | `dataset:export` |

To compare a branch with `prod`, you need the scope in both environments. The [audit log](../manage/audit-log.md) records who saw rows.

## Related pages

- See [Look at datasets](datasets.mdx#follow-a-column) to see where a column comes from.
- See [Review and publish a branch](publish.md) for what else the **Changes** page shows.
- See [Snapshots and builds](../concepts/snapshots.md) for what a fingerprint is.
