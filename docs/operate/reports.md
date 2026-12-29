---
title: "Share results in a report"
description: "Put charts, key figures, tables, and texts on a page for people who read results and don't build flows."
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

## Print it or save a chart

- **Print** arranges the report for paper, without the menus and in light colors. To get a PDF, choose it as the printer.
- To save a chart as a picture, point at it, click the arrow with the line, and choose PNG or SVG.

## When a report has an error

The [check](../build/edit-flows.md) reads the reports too. It finds a dataset, a column, or a query that no longer fits, also when the change is in a flow.
Such an error stops the publish of the branch, but never a build.

## Related pages

- See the [report reference](../reference/reports.md) for the file format.
- See [Explore data](explore-data.md) for the types of charts.
