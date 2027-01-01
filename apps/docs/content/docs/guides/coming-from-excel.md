---
title: "Coming from Excel"
description: "Turn a workbook that you update by hand into a flow that repeats the work: the counterpart of lookups, pivot tables, and formulas."
---

Many reports start as a workbook: every month, somebody pastes an export into it, pulls down the formulas, and refreshes the pivot table.
In datenstrecke, you describe that work once as a flow. After that, a build repeats it with the new export.

Excel stays useful for looking around and for small calculations by hand. A flow pays off when you repeat the same steps, when the export gets large, or when somebody has to understand how a number came about.

## What takes the place of what

| In Excel | In datenstrecke |
| --- | --- |
| A sheet with an export | A [dataset](../reference/datasets.md). Drag the file onto the canvas |
| A small table that you type, such as targets or rates | A [typed table](../build/edit-flows.mdx#type-or-paste-a-small-table). You can paste it from Excel |
| `XLOOKUP`, `VLOOKUP` | [Join](../reference/ops.md#join) |
| A pivot table | [Group and aggregate](../reference/ops.md#group_by), and [Pivot](../reference/ops.md#pivot) for the columns |
| `SUMIF`, `COUNTIF` | [Group and aggregate](../reference/ops.md#group_by) |
| A column with a formula | [Add columns](../reference/ops.md#with_columns) |
| `IF`, `IFS` | [If, then, else](../reference/ops.md#case) |
| Filter, sort | [Filter rows](../reference/ops.md#filter), [Sort](../reference/ops.md#sort) |
| Remove Duplicates | [Remove duplicates](../reference/ops.md#unique) |
| Text to Columns | [Split a column](../reference/ops.md#split_column) |
| `TRIM`, `UPPER`, `PROPER` | [Clean text](../reference/ops.md#clean_text) |
| A cell with a setting, such as the month | A [parameter](../build/parameters.md) |
| Charts on a sheet for others | A [report](../operate/reports.mdx) |

A formula in Excel belongs to a cell. Here, an expression belongs to a column and holds for every row, so nobody can overwrite it in row 4,711.

## Turn a monthly workbook into a flow

The example is a workbook with an export of orders, a sheet with the price of each product, and a pivot table with the sales of each region.

1. Start the Studio, and create an empty project. See the [quickstart](../quickstart.md).
1. Drag `orders.xlsx` and `prices.xlsx` from your computer onto the canvas.

    Each file becomes a dataset. The Studio looks into it and finds the table, also below a title. To read another sheet than the first one, select the dataset and choose it in the **Sheet** field.

1. Click the plus on the edge of `orders`, and choose **query**. Double-click the new transform to open the query builder.
1. Add the op **Join** with `prices` and the column that both have, such as `product`. This is the lookup.
1. Add the op **Add columns** with the name `sales` and the expression `quantity * price`.
1. Add the op **Group and aggregate** by `region`, with the sum of `sales`. This is the pivot table.

    The table below the steps shows the rows after each op, so you see at once when a step does something else than you meant.

1. Click **Done**, click **Save**, and then click **Build**.

Next month, drag the new export onto the dataset `orders` on the canvas, and choose what it is for:

- **Replace orders.xlsx** puts it in the place of the old file. Every branch reads the new rows, and `prod` does with its next build.
- **Read the new file on this branch** keeps the old file, and `prod` goes on with it until you [publish](../operate/publish.md).

A message names the columns that are gone or new. Then click **Build** again.

### Files with semicolons and decimal commas

A CSV file from a German Excel or an older program often has semicolons, numbers such as `1.234,56`, dates such as `31.12.2026`, and an encoding of its own.
The Studio sees that when you drop the file, and says what it has found. If something is wrong, [correct it in the form](../build/edit-flows.mdx#say-how-a-file-is-written).

## Let it run by itself

- **Read the file from where it arrives**, instead of uploading it: a folder, a bucket, or a database. See [Connections](../manage/connections.md). If each month has a file of its own, [read them all as one dataset](../reference/file-formats.md#read-several-files).
- **Check the data before you use it.** A [check](../build/checks.md) stops the build when a price is missing or an order is there twice. In a workbook, you often hear about that from the people who read it.
- **Build on a schedule**, or when a new file arrives, with a [trigger](../operate/triggers.md).
- **Give the result back as Excel.** [Download it](../operate/datasets.mdx#download-a-dataset) on the page of the dataset, or let the flow [write an `.xlsx` file](../reference/file-formats.md).

## What works differently

- **You don't change single cells.** To correct a value, change it in the source, or add a step that says what is corrected and why.
- **Columns have one type.** A column of numbers with the text "n/a" in it is a column of text. Clean it first, and then [change its type](../reference/ops.md#cast).
- **Every change has a history.** You work on a [branch](../concepts/environments.md), see what changed, and can go back.

## What's next

- See [Transform data](../build/transform-data.mdx) for the query builder.
- See [Check your data](../build/checks.md) for the kinds of checks.
- See [Share results in a report](../operate/reports.mdx) for charts and key figures.
