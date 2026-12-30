---
title: "Share results in a report"
description: "Put charts, key figures, tables, and texts on a page for people who read results and don't build flows, show it on a full screen, or send it by email."
---

A report is a page to read: charts, key figures, tables, and texts, with the data of the environment that you look at.
It is a file of the project, such as `reports/sales.yaml`. A branch can change it, and `prod` shows the change once the branch is [published](publish.md).

To read one, click **Reports** in the sidebar, and then click its title. The line below the title says when the oldest data on the page was built.

![A report of the bike share example: two filters, four key figures, one of them with a trend and a goal, the trips of each week as stacked areas for three districts, and the share of members and casual riders as bars](../images/report.png)

## Make a report

You need a branch and the scope `flow:write`.

1. Click **Reports** in the sidebar, and then **New report**. Give it a title.
1. Choose what comes first: a **Chart**, a **Key figure**, a **Table**, or a **Text**.
1. For a chart or a table, choose a dataset, or switch to **Query** and write a `SELECT` over your datasets. The preview shows the result at once.
1. Click **Add to the report**. Everything else comes from **Add** at the top.
1. Click **Save**. This is one commit on your branch.

You can also start where you explore: click **Add to report** above a [chart of a dataset](explore-data.md#draw-a-chart) or above the [result of a query](explore-data.md#query-all-datasets-with-sql). The filters above a chart come along with it.

A chart without a title says itself what it shows.

## Arrange a report

Open the report on a branch, and click **Edit**. The page stays as its readers see it, and you change it where it stands.

![A report while it is edited: the page with its tiles, one of them chosen with its tools on the upper edge, and Add, undo, Sharing and Save in the bar at the top](../images/report-edit.png)

| To | Do this |
| --- | --- |
| Move a tile | Drag it. The others make room, and no gap stays above them. |
| Change its size | Drag one of its edges or corners. |
| Change a title, a note, or the description | Click it and type. |
| Write a text | Click the text. It is [Markdown](../reference/reports.md#text). |
| Change what a chart or a table shows | Point at the tile, and click the pencil. |
| Duplicate or remove a tile | Point at it, and click the button for it. |
| Hide a title, or choose a width | Open the menu of the tile. |

A page has twelve columns. On a phone, the tiles stand below each other in the order in which you read the page, and two key figures fit in a line. There you can change what is in the tiles, but to move them, open the report on a wider screen.

**Undo** takes back every change since you began to edit, one after the other. If you leave the page before you save, the Studio asks whether to discard the changes.

| Keys | What they do |
| --- | --- |
| <kbd>⌘</kbd><kbd>S</kbd> | Save |
| <kbd>⌘</kbd><kbd>Z</kbd>, <kbd>⇧</kbd><kbd>⌘</kbd><kbd>Z</kbd> | Undo and redo |
| <kbd>⌘</kbd><kbd>D</kbd>, <kbd>⌫</kbd> | Duplicate or remove the chosen tile |
| <kbd>⌘</kbd><kbd>C</kbd>, <kbd>⌘</kbd><kbd>V</kbd> | Copy the chosen tile, and paste it here or into another report |
| Arrow keys | Move a tile, once the button **Move** of the tile has the focus. With <kbd>⇧</kbd>, they change its size |

On Windows and Linux, <kbd>Ctrl</kbd> takes the place of <kbd>⌘</kbd>.

To use a report as the start of another one, choose **Duplicate the report** in its menu. The copy is sent to nobody by email.

To write the file yourself, click **Open as text** in the menu of the report. The [report reference](../reference/reports.md) lists all fields.

## Show how a number changes

A **Key figure** is one number. Two settings give it a meaning:

- **Compare over time** takes a column with dates. The tile then shows the last period, how much it differs from the period before, and a line of all periods. Choose under **The last** how long a period is.
- **Goal** is the number to reach. The tile shows how much of it is there.

The last period may still be going on. A month that has only begun is lower than a whole one, so choose a period that is complete when people read the report. The arrow has no color, because only you know whether more is better.

## Let readers filter

A filter lets everybody who reads the report narrow it down, for example to one district or to the last 30 days.

1. While you edit the report, click **Add** > **Filter for readers**.
1. Choose the column, and give the filter a name if the one of the column says too little.
1. Click **Save**.

The filters stand above the page and stay in view while it scrolls. What they offer depends on the column: a list for text, two ends for numbers, and also spans such as **Last 30 days** for dates. These spans end with the newest day in the data, and not with today.

- **A filter counts for every chart and table that has the column.** If a query leaves the column out, its tile shows all rows, and says so below: `not filtered by district`.
- **What a reader chooses changes nothing for others.** It is a part of the address, so a copied link shows the same numbers.
- **Everybody who sees the numbers sees the values of the column**, as far as the tiles show their rows. Keep that in mind for a report that is open to viewers, and don't offer a column with names or addresses there.

## Add totals, shares, and colors to a table

1. Open the report on a branch, and click **Edit**.
1. Point at the table, and click the pencil.
1. On the right, add what the table needs:

    | Setting | What it does |
    | --- | --- |
    | **Totals of all rows** | A last row with a number below each column that you choose: the sum, or the mean, the median, the smallest or largest value, the number of rows, or the number of different values. |
    | **And for each** | Also a row of totals for each value of a column, such as each district. Rows with the same value then stand below each other. |
    | **Shares of the total** | Shows the numbers of a column as percentages of its sum. Point at a cell to see its number. |
    | **Colors of cells** | **Low to high** colors a column of numbers from pale to strong. **Less than**, **is**, and the others color only the cells that fit, such as red for less than 0. |

1. Click **Apply**, and then **Save**.

Totals and shares count all rows of the dataset or the query, and not only the ones that the table shows. If it shows only a part, the line below it says so, as in `8 of 24 rows · totals count all of them`.
A mean is taken of the rows too, and never of the means above it. The [report reference](../reference/reports.md#table) says how missing values count.

## Decide who sees the numbers

A chart can show the values of single rows, for example the highest salary for each name. So the numbers of a report follow these rules:

| Where | Who sees the numbers |
| --- | --- |
| On a branch | Whoever may see rows there, with the scope `dataset:preview`. |
| In `prod` | The same people. |
| In `prod`, with **For viewers too** switched on under **Sharing** | Everybody who may see the datasets, with the scope `dataset:read`. The role `viewer` has it. |

Everybody else sees the titles and the texts, and a note in the place of the numbers.

**For viewers too** is off at first. Before you switch it on, make sure that no chart, table, query, or filter of the report tells more about a person than its readers may know.
The switch counts only in `prod`, because a report gets there through a publish. On a branch, somebody who may write flows but not see rows could otherwise read them through a report.

Each look at the numbers of a report is recorded in the [audit log](../manage/audit-log.md) with the datasets that it read.

## Send a report by email

A report can go out by email each time a build in `prod` has renewed its data.

!!! warning

    Whoever gets the email sees the numbers of the report, also without an account, and can forward them. The rules above don't apply to it.

You need an [email channel](notifications.md#add-a-channel) for each address, and a mail server or a provider, which an administrator [sets up](../self-hosting/configuration.md#email).

1. Open the report on a branch, and click **Edit**.
1. Click **Sharing**, and select the channels under **Send by e-mail**.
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
| A key figure | The number, with its change and its goal. |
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
On the full screen, the report reads its numbers again every five minutes, so a screen on the wall stays up to date. Each time counts as a look in the [audit log](../manage/audit-log.md). Elsewhere, click the arrow next to the time of the data.

## Print it, or save a tile

- **Print** arranges the report for paper, without the menus and in light colors, and with what the filters show. To get a PDF, choose it as the printer.
- To see a chart or a table large, point at it and click **Enlarge**.
- To save a chart as a picture, point at it, click the arrow with the line, and choose PNG or SVG.
- To save the numbers of a tile for a spreadsheet, point at it and click **Save the numbers as CSV**. The file holds what the tile shows. It needs the scope `dataset:export`.

## When a report has an error

The [check](../build/edit-flows.md) reads the reports too. It finds a dataset, a column, or a query that no longer fits, also when the change is in a flow.
Such an error stops the publish of the branch, but never a build.

## Related pages

- See [Send notifications](notifications.md) for messages about failed runs and checks.
- See the [report reference](../reference/reports.md) for the file format.
- See [Explore data](explore-data.md) for the types of charts.
