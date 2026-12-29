---
title: "Explore data"
description: "Filter rows, draw charts, find correlations, and query all datasets with SQL, without a notebook."
---

The Studio answers questions about your data without a flow and without a notebook.
Everything on this page reads the datasets of the environment that the branch switcher names, and changes nothing.

It reads the current snapshot with all of its rows. A dataset without a snapshot is read in place or computed, which can take longer.
The work runs beside the builds, so a long build doesn't hold it up. A question that takes longer than two minutes is stopped.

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

## Draw a chart

1. Open the **Charts** tab of a dataset.
1. Choose the type of the chart.
1. Choose the columns on the right.

![The Charts tab of the features dataset with bars for the mean spend of each country, in one color for each plan](../images/dataset-charts.png)

| Type | Shows |
| --- | --- |
| **Bars** | A value for each text, number, or time: the number of rows, or the sum, mean, median, smallest, largest, or number of different values of a column. |
| **Line** | The same values, connected. Use it for times. |
| **Histogram** | How the values of a column are distributed. |
| **Scatter** | Two columns of numbers against each other, with one dot for each row. |
| **Box plot** | How the numbers of a column spread for each value of another one. The box holds the middle half, and the lines reach to the last values that aren't outliers. |

Good to know:

- **Color** splits a chart by the values of another column. The most frequent four have a color each, and all others share the color **Other**.
- Text shows its values with the highest numbers first. The line below the title says how many values were left out.
- Numbers are put into bins with round ends, and times into hours, days, weeks, months, quarters, or years.
- A scatter chart draws at most 2,000 rows, taken evenly from all of them.
- The filters of the **Data** tab count for the charts too.

The chart, the filters, and the tab are part of the address of the page. To keep a chart or to share it, copy the address.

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

To keep the result of a query, add an [`sql` transform](../reference/transforms.md#sql) with the same statement to a flow.

## Who can explore

Correlations and statistics need the scope `dataset:read`. Rows, charts, and queries need `dataset:preview`, because they show values of single rows.
Each look at rows, each chart, and each query is recorded in the [audit log](../manage/audit-log.md) with the datasets that it read.

## Related pages

- See [Look at datasets](datasets.md) for the statistics of a column and for downloads.
- See [Explore data in a notebook](../build/notebooks.md) for everything that needs Python.
