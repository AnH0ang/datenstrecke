---
title: "Explore data"
description: "Filter rows, draw charts, find correlations, and query all datasets with SQL, without a notebook."
---

The Studio answers questions about your data without a flow and without a notebook.
Everything on this page reads the datasets of the environment that the branch switcher names, and changes nothing.

It reads the current snapshot with all of its rows. A dataset without a snapshot is read in place or computed, which can take longer.
The work runs on the `interactive` pool. A question that takes longer than two minutes is stopped.

## Filter and sort the rows

1. Click **Datasets** in the sidebar, and then click a dataset.
1. Open the **Data** tab.
1. Click **Add a filter**, and choose a column, a comparison, and a value.
1. Press Enter, or click **Apply**.

![The Data tab of the features dataset with the filter spend more than 500 above the table](../images/dataset-data.png)

A row shows only if it fits every filter. The line above the filters says how many rows do.

- To compare text, use **is**, **contains**, or **starts with**. The last two ignore the difference between upper and lower case.
- To compare a date, write it as `2026-12-31`. Write a time as `2026-12-31 14:30`, in UTC if the column has a time zone.
- **is not** also keeps the rows without a value. To leave them out, add the filter **is not null**.

Click the header of a column to sort by it, and click it again to turn the order around. This sorts all rows, not only the ones on the page.
The arrows at the top right go to the next and the previous 1,000 rows.

## Copy cells and rows

Every table of rows in the Studio, such as a preview or the result of a query, lets you copy a part of it into Excel or into a text.

1. Drag over the cells that you want. To take whole rows, click or drag over their numbers on the left.
1. Press Ctrl+C, or ⌘+C on a Mac.

The bar at the bottom of the table says how much is selected. To put the names of the columns above the cells, click **Copy with header** there.

| With the keyboard | Does |
| --- | --- |
| Arrow keys, <kbd>Page Up</kbd> and <kbd>Page Down</kbd> | Move to another cell |
| <kbd>Shift</kbd> and one of these keys, or <kbd>Shift</kbd> and a click | Selects up to there |
| <kbd>Shift+Space</kbd> | Selects the whole rows |
| <kbd>Ctrl+A</kbd>, or <kbd>⌘+A</kbd> on a Mac | Selects everything that the table holds, which is at most one page of 1,000 rows |
| <kbd>Esc</kbd> | Takes the selection back |

Values are copied in full, with a point in decimal numbers and without the commas that the table shows in large ones. A cell without a value is empty.
A drag inside a single cell marks a part of its text. To get all rows of a dataset, [download it](datasets.md#download-a-dataset).

## Draw a chart

1. Open the **Charts** tab of a dataset.
1. Choose the type of the chart.
1. Choose the columns on the right.

![The Charts tab of the features dataset with bars for the mean spend of each country, in one color for each plan](../images/dataset-charts.png)

| Type | Shows |
| --- | --- |
| **Bars** | A value for each text, number, or time: the number of rows, or the sum, mean, median, smallest, largest, or number of different values of a column. |
| **Line** | The same values, connected. Use it for times. |
| **Area** | The same values as an area. With a color, sums and numbers of rows stand on each other. |
| **Histogram** | How the values of a column are distributed. |
| **Scatter** | Two columns of numbers against each other, with one dot for each row. |
| **Box plot** | How the numbers of a column spread for each value of another one. The box holds the middle half, and the lines reach to the last values that aren't outliers. |
| **Heat map** | A value for each pair of places on two axes, such as weekday and hour. The stronger the color, the higher the value. |
| **Key figure** | One number for all rows. |

Good to know:

- **Color** splits a chart by the values of another column. The most frequent four have a color each, and all others share the color **Other**.
- Text shows its values with the highest numbers first. The line below the title says how many values were left out.
- Numbers are put into bins with round ends, and times into hours, days, weeks, months, quarters, or years.
- A scatter chart draws at most 2,000 rows, taken evenly from all of them.
- **Share of the whole** makes all bars or areas equally high and shows each color in percent. It needs a color, and a sum or the number of rows.
- **Logarithmic axis** makes small values visible next to very large ones. It has no place for 0 and for negative numbers.
- **Add a line** draws a line at a value, such as a target.
- The filters of the **Data** tab count for the charts too.

To keep a chart, click **Add to report**. A [report](reports.md) shows it to other people with the newest data.
To use it elsewhere, click **Picture** and choose PNG or SVG.
The chart, the filters, and the tab are also part of the address of the page, so you can send a chart as a link.

## Find what goes together

Open the **Correlations** tab of a dataset.

![The Correlations tab of the features dataset: the columns ranked by their relation to churned, and a matrix of every pair of columns](../images/dataset-correlations.png)

**Relation to a target** ranks the columns by how much they say about the column that you want to predict. If a model is trained on the dataset, directly or further down, its target is chosen already.
**Every pair of columns** shows a matrix of the first 30 columns. Click a pair to see it in a chart.

How two columns are compared depends on their types:

| Columns | Measure | Range |
| --- | --- | --- |
| Two numbers | Pearson correlation. It finds relations that follow a line. | -1 to 1 |
| Text and a number | Correlation ratio: how much of the spread of the number the groups explain. | 0 to 1 |
| Two texts | Cramér's V, corrected for the number of values. | 0 to 1 |

Dates count as numbers, and true and false as 1 and 0.
Text with more than 50 different values, such as a name, and nested columns are left out.
In a dataset with more than 100,000 rows, the measures come from about that many, taken evenly from all of them.

!!! note

    A strong relation can also mean that a column gives the answer away, such as a cancellation date for a model that predicts churn. Leave such a column out of the features.

## Query all datasets with SQL

1. Click **Query** in the sidebar.
1. Write a query. Each dataset is a table with the name of the dataset.
1. Press Ctrl+Enter, or ⌘+Enter on a Mac.

![The Query page: the datasets with their columns on the left, a query that joins two datasets, and its rows](../images/query.png)

```sql
SELECT f.plan, COUNT(*) AS customers, AVG(f.spend) AS spend
FROM features f
GROUP BY f.plan
ORDER BY spend DESC
```

A query is one statement that starts with `SELECT` or `WITH`, in [Polars SQL](https://docs.pola.rs/user-guide/sql/intro/).
It can use `${params.NAME}` and `${run.date}`, as [expressions](../reference/expressions.md) do. It can't read files or change anything.

- The table shows the first 1,000 rows, and the line above it says how many there are.
- Click **Chart** to draw the result. A chart counts all rows of the result.
- **Recent** holds your last 20 queries. They stay in your browser, and nobody else sees them.
- **Copy link** copies an address that opens the page with this query, and with its chart if you look at one. Send it to somebody who has access to the project. The query is in their editor then, and runs only when they click **Run**. It stands behind the `#` of the address, which a browser doesn't send to the server, so no log holds it.

To keep a query or its result:

- **Add to report** puts the table or the chart into a [report](reports.md).
- **Add to the flow** makes an [`sql` transform](../reference/transforms.md#sql) of the query. It shows up on the canvas as an unsaved change, and its result is a dataset that every build keeps current.
- **Download** saves all rows as CSV, Excel, or Parquet, also the ones that the table doesn't show. This needs the scope `dataset:export`.

## Who can explore

Correlations and statistics need the scope `dataset:read`. Rows, charts, and queries need `dataset:preview`, because they show values of single rows. A report can show its charts [to more people](reports.md#decide-who-sees-the-numbers).
Each look at rows, each chart, and each query is recorded in the [audit log](../manage/audit-log.md) with the datasets that it read.

## Related pages

- See [Look at datasets](datasets.md) for the statistics of a column and for downloads.
- See [Share results in a report](reports.md) to show charts to other people.
- See [Explore data in a notebook](../build/notebooks.md) for everything that needs Python.
