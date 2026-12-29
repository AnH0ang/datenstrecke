---
title: "Share results in a report"
description: "Put charts, key figures, tables, and texts on a page for people who read results and don't build flows, show it on a full screen, or send it by email."
---

A report is a page to read: charts, key figures, tables, and texts, with the data of the environment that you look at.
It is a file of the project, such as `reports/sales.yaml`. A branch can change it, and `prod` shows the change once the branch is [published](publish.md).

To read one, click **Reports** in the sidebar, and then click its title. The line below the title says when the oldest data on the page was built.

![A report of the bike share example: four key figures, the trips of each week as stacked areas for three districts, and the share of members and casual riders as bars](../images/report.png)

## Add something to a report

You need a branch and the scope `flow:write`.

1. Draw a [chart of a dataset](explore-data.md#draw-a-chart), or [run a query](explore-data.md#query-all-datasets-with-sql).
1. Click **Add to report** above the chart or the table.
1. Choose the report, or **New report**, and give it a title.
1. Click **Add**. This is one commit on your branch.

A chart without a title says itself what it shows. The filters above a chart come along with it.

## Change a report

1. Open the report on a branch, and click **Edit**.
1. In the list on the right, change the titles and the widths, drag the items into another order, or remove some. **Add a text** adds a paragraph in Markdown.
1. Click **Save**.

![A report while it is edited: the page with its charts on the left, and on the right a list with the title and the width of each item](../images/report-edit.png)

The page on the left shows every change at once. If you leave the page before you save, the Studio asks whether to discard the changes. To change what a chart shows, point at it and click the arrow in its corner. It opens in the chart builder, from where you can add the new version.

To write the file yourself, click **Open as text** in the menu of the report. The [report reference](../reference/reports.md) lists all fields.

## Add totals, shares, and colors to a table

1. Open the report on a branch, and click **Edit**.
1. In the list on the right, under the table, open **Totals and colors**.
1. Add what the table needs:

    | Setting | What it does |
    | --- | --- |
    | **Totals of all rows** | A last row with a number below each column that you choose: the sum, or the mean, the median, the smallest or largest value, the number of rows, or the number of different values. |
    | **And for each** | Also a row of totals for each value of a column, such as each district. Rows with the same value then stand below each other. |
    | **Shares of the total** | Shows the numbers of a column as percentages of its sum. Point at a cell to see its number. |
    | **Colors of cells** | **Low to high** colors a column of numbers from pale to strong. **Less than**, **is**, and the others color only the cells that fit, such as red for less than 0. |

1. Click **Save**.

Colors show at once. New totals and shares show once the report is saved.

Totals and shares count all rows of the dataset or the query, and not only the ones that the table shows. If it shows only a part, the line below it says so, as in `8 of 24 rows · totals count all of them`.
A mean is taken of the rows too, and never of the means above it. The [report reference](../reference/reports.md#table) says how missing values count.

## Decide who sees the numbers

A chart can show the values of single rows, for example the highest salary for each name. So the numbers of a report follow these rules:

| Where | Who sees the numbers |
| --- | --- |
| On a branch | Whoever may see rows there, with the scope `dataset:preview`. |
| In `prod` | The same people. |
| In `prod`, with **For viewers too** switched on | Everybody who may see the datasets, with the scope `dataset:read`. The role `viewer` has it. |

Everybody else sees the titles and the texts, and a note in the place of the numbers.

**For viewers too** is off at first. Before you switch it on, make sure that no chart, table, or query of the report tells more about a person than its readers may know.
The switch counts only in `prod`, because a report gets there through a publish. On a branch, somebody who may write flows but not see rows could otherwise read them through a report.

Each look at the numbers of a report is recorded in the [audit log](../manage/audit-log.md) with the datasets that it read.

## Send a report by email

A report can go out by email each time a build in `prod` has renewed its data.

!!! warning

    Whoever gets the email sees the numbers of the report, also without an account, and can forward them. The rules above don't apply to it.

You need an [email channel](notifications.md#add-a-channel) for each address, and a mail server, which an administrator sets up with the [`SMTP_` variables](../self-hosting/configuration.md#email).

1. Open the report on a branch, and click **Edit**.
1. Under **Send by e-mail**, select the channels.
1. Click **Save**.
1. [Publish the branch](publish.md). The section **Before publishing** says which reports go to whom from then on.

Only what is published on `main` counts, so nothing is sent without somebody who may publish. Whoever may change the channels of the project decides which address a channel stands for.

### When it is sent

- **After a run in `prod`** that brought a new snapshot of a dataset that the report shows. It's sent once for each such run, whoever or whatever started the run.
- **Not after a run that renewed nothing of the report**, and never from a branch.
- **Not when the data came only halfway:** if a step behind the report failed or was skipped, the next run that repairs it sends the report. The [event](notifications.md#choose-when-to-send) **A run fails** tells you about the failure.
- **Not after a cancelled run.**

A dataset without a snapshot, such as a file that is read in place, doesn't count, because nobody can tell when it's new. If the report shows a dataset with `stored: false`, the datasets that it's read from count.

### What the email holds

The email has the title, the description, and the texts of the report, a link to it, and the time of its oldest data. If a dataset is older than it [may get](../reference/datasets.md#highest-age), the email says so at the top.
Mail programs can't draw charts, so the numbers stand in their place:

| Item | In the email |
| --- | --- |
| A key figure | The number. |
| A table | Up to 50 rows, with all totals and shares, and without colors. |
| Bars, lines, areas, and histograms | A table with a row for each place on the axis: the newest 12 of a time, or else the first 12. |
| Box plot | The same, with the median and how far the values spread. |
| Heat map | Its 12 highest values. |
| Scatter chart | Only its title and the number of rows. |

The email has a version without HTML too, for programs that show only text. The [audit log](../manage/audit-log.md) records which channel got which report, with the datasets in it.

### When it doesn't arrive

A failed email never fails a run. The channel shows the error under **Settings** > **Notifications**, in the column **Last message**.
The server tries again for about an hour, only for the channels that don't have the report yet. After that, it tries again at the end of the next run in `prod`. A newer version of the report takes the place of one that didn't arrive.

## Show it on a full screen

For a meeting or a screen on the wall, click **Full screen** above the report, or press <kbd>F</kbd>. The report then fills the screen without the menus of the Studio. To go back, press <kbd>Esc</kbd> or click the arrows in the corner.

The address of the page ends with `full=true` then. Open it as it is to start without the menus, for example on a screen that nobody sits at. The browser keeps its own bars in this case, because it hides them only for a click or a key.
The report doesn't read new numbers by itself. To read them, click the arrow next to the time of the data, or load the page again.

## Print it or save a chart

- **Print** arranges the report for paper, without the menus and in light colors. To get a PDF, choose it as the printer.
- To save a chart as a picture, point at it, click the arrow with the line, and choose PNG or SVG.

## When a report has an error

The [check](../build/edit-flows.md) reads the reports too. It finds a dataset, a column, or a query that no longer fits, also when the change is in a flow.
Such an error stops the publish of the branch, but never a build.

## Related pages

- See [Send notifications](notifications.md) for messages about failed runs and checks.
- See the [report reference](../reference/reports.md) for the file format.
- See [Explore data](explore-data.md) for the types of charts.
