---
title: "Transform data"
description: "Join, group, or filter with a node of its own, build a query op by op in the query builder, or write one SQL statement."
---

Most transformations need no code.
A `query` transform applies an ordered list of ops to a dataset. For the ops that work on whole tables, such as `join` and `group_by`, there is also a transform that does only that. A `sql` transform runs one Polars SQL statement over one or more datasets.
All of them compile to a lazy Polars plan, so the engine reads only the columns and rows that the result needs.

## Choose between a node and a step

The following ops are steps in the query builder and also nodes on the canvas: `filter`, `sort`, `top`, `sample`, `unique`, `group_by`, `window`, `pivot`, `join`, `join_asof`, `join_fuzzy`, `join_near`, `join_area`, and `concat`.
Both have the same form and give the same rows. Choose by what you want to see:

- **A node of its own** shows on the canvas what happens to the data, and its result is a dataset that you can open, check, and use in several places. It suits the large moves of a flow, such as joining two sources.
- **A step in a query** keeps a chain of small changes together in one place, with the rows after each step. It suits cleaning and computing columns.

To add a node, click the plus on the edge of a dataset and choose the type, such as **join** under **Combine**.
The inspector shows its settings. To see its rows while you edit, click **Open it with its rows**.

![A join on the canvas with two inputs, and its form in the inspector: the key columns, the rows to keep, and a switch for the rows without a match](../images/join-node.png)

Each node keeps a snapshot of its result. For an intermediate result that nobody looks at, turn off **Keep a snapshot** on its dataset, and nothing is stored twice.

## Build a query in the query builder

The query builder shows the ops of a `query` transform as a list, with the data after each one. The Studio calls an op a step.

1. On the canvas, click a `query` transform.
1. In the inspector, click **Open the query builder**.

![The query builder of a query transform: its ops on the left, the form of the selected op, and a table of sample rows after that op](../images/query-builder.png)

The left side lists the input `data` and the ops in order. The middle shows the form of the selected op. The table at the bottom shows a sample of the data.

### Add an op

1. Click **Add a step**.
1. Choose an op, such as **Filter rows** or **Join**.
1. Fill in the form of the op.

The table updates as you type. To compare the data before and after the selected op, click **Before** or **After step**.

To start an op from a column, click the button next to a column name in the table, and then choose an action such as **Filter rows**, **Rename**, **Change the type**, or **Group by it**.

The button offers what fits the type of the column. For a text, that includes **Extract with a pattern**, **Parse dates**, and **Map its values**.

### Filter with a condition

A condition is a list of rows, each with a column, an operator, and a value. Choose **and** or **or** in the second row.
Click the value to see the most frequent ones of the column, with how often they occur. You can also choose a parameter or another column, or type any value.

The flow file holds the condition as an [expression](../reference/expressions.md), and the Studio reads it back into rows. To write the expression yourself, click **Write an expression instead**. An expression that says more than rows can show, such as `amount * 2 > limit`, stays an expression.

### Let the Studio find patterns, formats, and fields

Some forms look at the values of the column and suggest what to write:

- **Extract with a pattern**: mark the part that you want in one of the values, with the mouse or with Shift and the arrow keys. The Studio writes a pattern that finds it, and shows what the pattern finds in the other values. If it finds the wrong part somewhere, mark the right one there too.
- **Parse dates**: click one of the formats that fit. Each one shows how it reads a value, so that you can tell 3 April from 4 March. If some values are left, the form suggests another format for them.
- **Unpack JSON**: click **Take all fields** to get every field with its type.
- **Map values**: click **Fill in the values of the column** to list them.
- **Pivot**: click **List the values that are there now**, or leave the list empty to find them with every build.

The suggestions come from a sample of the rows, so a rare value can be missing.

### Apply an op to many columns

Many ops change several columns at once. In place of a list, click **Choose by type or name instead**, for example to round all columns that hold numbers. The rule also reaches columns that are added later. See [Choose columns by a rule](../reference/ops.md#choose-columns-by-a-rule).

To compute an expression for many columns, use **Same for many columns**.

### Reorder or remove an op

To move an op, click **Move up** or **Move down** on it.
To remove an op, click **Remove the step**.

### Finish

To go back to the flow, click **Done**. Your ops are part of the unsaved edits of the flow, so [save them](edit-flows.md#save-your-edits) next.

## The ops

The query builder offers 44 ops, in groups. Each one is an entry in the `ops` list of the transform. The ones with a ◆ are also [nodes of their own](#choose-between-a-node-and-a-step).

### Rows

| Name in the Studio | Op | What it does |
| --- | --- | --- |
| **Filter rows** | [`filter`](../reference/ops.md#filter) ◆ | Keeps the rows that meet a condition. |
| **Sort** | [`sort`](../reference/ops.md#sort) ◆ | Orders the rows. |
| **Top rows of each group** | [`top`](../reference/ops.md#top) ◆ | Keeps the largest, newest, or first rows of each group. |
| **Limit rows** | [`limit`](../reference/ops.md#limit) | Keeps the first rows. |
| **Random sample** | [`sample`](../reference/ops.md#sample) ◆ | Keeps some rows, or as many of each group. |
| **Remove duplicates** | [`unique`](../reference/ops.md#unique) ◆ | Keeps one row per key, and can count the copies. |
| **Drop rows with nulls** | [`drop_nulls`](../reference/ops.md#drop_nulls) | Removes rows that miss a value. |

### Columns

| Name in the Studio | Op | What it does |
| --- | --- | --- |
| **Add columns** | [`with_columns`](../reference/ops.md#with_columns) | Computes new columns or replaces existing ones. |
| **If, then, else** | [`case`](../reference/ops.md#case) | Gives each row the value of the first condition that is true. |
| **Map values** | [`map_values`](../reference/ops.md#map_values) | Replaces the values of a column by new ones. |
| **Window** | [`window`](../reference/ops.md#window) ◆ | Computes ranks, earlier rows, and running and moving values. |
| **Same for many columns** | [`across`](../reference/ops.md#across) | Computes one expression for many columns. |
| **Fill nulls** | [`fill_null`](../reference/ops.md#fill_null) | Replaces missing values. |
| **Keep columns** | [`select`](../reference/ops.md#select) | Chooses columns and their order. |
| **Drop columns** | [`drop`](../reference/ops.md#drop) | Removes columns. |
| **Rename columns** | [`rename`](../reference/ops.md#rename) | Gives columns new names. |
| **Change types** | [`cast`](../reference/ops.md#cast) | Casts columns to other types. |
| **Unpack JSON** | [`unpack`](../reference/ops.md#unpack) | Turns the fields of objects into columns. |

### Numbers

| Name in the Studio | Op | What it does |
| --- | --- | --- |
| **Round** | [`round`](../reference/ops.md#round) | Rounds numbers. |
| **Keep within bounds** | [`clip`](../reference/ops.md#clip) | Clips numbers that are too small or too large. |
| **Sort into bins** | [`bin`](../reference/ops.md#bin) | Turns numbers into a few ranges. |
| **Scale** | [`scale`](../reference/ops.md#scale) | Standardizes numbers, or brings them between 0 and 1. |
| **Outliers** | [`outliers`](../reference/ops.md#outliers) | Marks, drops, clips, or clears values that are far away. |

### Text

| Name in the Studio | Op | What it does |
| --- | --- | --- |
| **Clean text** | [`clean_text`](../reference/ops.md#clean_text) | Trims, changes capitals, and removes accents. |
| **Find and replace** | [`replace`](../reference/ops.md#replace) | Replaces a text or a pattern. |
| **Split a column** | [`split_column`](../reference/ops.md#split_column) | Divides a text into columns. |
| **Extract with a pattern** | [`extract`](../reference/ops.md#extract) | Takes a part of a text. |
| **Hash** | [`hash`](../reference/ops.md#hash) | Replaces values by a hash, so that equal ones stay equal. |
| **Mask** | [`mask`](../reference/ops.md#mask) | Hides the characters of a value. |

### Dates and places

| Name in the Studio | Op | What it does |
| --- | --- | --- |
| **Parse dates** | [`parse_dates`](../reference/ops.md#parse_dates) | Reads dates from text. |
| **Parts of a date** | [`date_parts`](../reference/ops.md#date_parts) | Takes the year, the month, the weekday, and more. |
| **Time between dates** | [`date_diff`](../reference/ops.md#date_diff) | Counts days, months, or hours. |
| **Distance** | [`distance`](../reference/ops.md#distance) | Measures the way between two places. |

### Combine

| Name in the Studio | Op | What it does |
| --- | --- | --- |
| **Join** | [`join`](../reference/ops.md#join) ◆ | Adds the columns of another input. |
| **Join the nearest in time** | [`join_asof`](../reference/ops.md#join_asof) ◆ | Joins the nearest earlier or later row. |
| **Join similar texts** | [`join_fuzzy`](../reference/ops.md#join_fuzzy) ◆ | Joins names that are written alike. |
| **Join places nearby** | [`join_near`](../reference/ops.md#join_near) ◆ | Joins the nearest place, or all within a distance. |
| **Join the area around** | [`join_area`](../reference/ops.md#join_area) ◆ | Finds the polygon that each place lies in. |
| **Append rows** | [`concat`](../reference/ops.md#concat) ◆ | Adds the rows of other inputs. |

### Reshape

| Name in the Studio | Op | What it does |
| --- | --- | --- |
| **Group and aggregate** | [`group_by`](../reference/ops.md#group_by) ◆ | Gives one row per group. |
| **Pivot** | [`pivot`](../reference/ops.md#pivot) ◆ | Turns the values of a column into columns. |
| **Unpivot** | [`unpivot`](../reference/ops.md#unpivot) | Turns columns into rows. |
| **Transpose** | [`transpose`](../reference/ops.md#transpose) | Swaps rows and columns. |
| **Explode lists** | [`explode`](../reference/ops.md#explode) | Gives one row per list item. |

For the fields of each op, see the [op reference](../reference/ops.md).

## Write expressions

Ops such as `filter`, `with_columns`, and `group_by` take expressions in Polars SQL:

```yaml
ops:
  - filter: ts >= ${params.train_start} AND kind = 'purchase'
  - with_columns:
      tenure_days: DATEDIFF('day', signup_date, ${run.date})
      spend: COALESCE(spend, 0)
  - group_by:
      by: [customer_id]
      agg:
        n_purchases: COUNT(*) FILTER (WHERE kind = 'purchase')
        spend: SUM(amount)
```

An expression can use the parameters of the project as `${params.NAME}` and the date of the run as `${run.date}`. See [Expressions](../reference/expressions.md).

## Join another dataset

The ops of a `query` transform start from its input `data`.
A `concat` op, and every op whose name starts with `join`, reads a second dataset. Name that dataset in the `inputs` of the transform, under a port that you choose, and refer to the port in the `with` field of the op:

```yaml title="flows/features.yaml"
transforms:
  join_features:
    type: query
    inputs: {data: customers, activity: activity}
    outputs: {data: features}
    ops:
      - join: {with: activity, on: [customer_id], how: left}
      - drop: [email, signup_date, last_seen]
```

Here the port has the name of the dataset that it reads, but it doesn't have to. With `inputs: {data: customers, a: activity}`, the op reads `with: a`.

## Keep the rows that an op leaves out

A `filter` drops rows, and an `inner` join drops the ones without a match. To look at them, send them to a dataset of their own:

1. In the form of **Filter rows**, turn on **Send the other rows to a dataset of their own**. In the form of **Join**, there is one switch for each side.
1. The transform gets another output, and the canvas shows the new dataset next to the first one.

```yaml title="flows/orders.yaml"
transforms:
  clean_orders:
    type: query
    inputs: {data: orders, customers: customers}
    outputs: {data: orders_clean, rejected: orders_rejected, lost: orders_without_customer}
    ops:
      - filter: {where: amount > 0, rest: rejected}
      - join: {with: customers, on: [customer_id], unmatched: lost}
```

These datasets are like any other: they can have checks, and other transforms can read them. If you turn the switch off, the output goes away again.

## Write a sql transform

When a transformation reads better as one statement, use a `sql` transform.
Each port in its `inputs` is a table name in the statement:

```yaml title="flows/features.yaml"
transforms:
  rate_by_plan:
    type: sql
    inputs: {f: features}
    outputs: {data: churn_by_plan}
    query: |
      SELECT plan, COUNT(*) AS customers, AVG(CAST(churned AS DOUBLE)) AS churn_rate
      FROM f
      GROUP BY plan
      ORDER BY churn_rate DESC
```

In the Studio, select the transform and click **Open the SQL editor** in the inspector.

## Export a transform as Polars code

To continue a transform in Python, export it. That works for `query` and `sql` transforms, and for the ones that are a single op.
In the Studio, the **Code** tab of the inspector shows the transform as a Python function that you can paste into a `python` transform.
On the command line, run the following command:

```bash
datenstrecke export summarize_activity
```

```python
import polars as pl


def summarize_activity(data: pl.LazyFrame) -> pl.LazyFrame:
    lf = data
    lf = lf.filter(pl.sql_expr("ts >= DATE '2026-01-01'"))
    lf = lf.group_by(['customer_id']).agg(
        pl.sql_expr('COUNT(*)').alias('n_events'),
        pl.sql_expr("COUNT(*) FILTER (WHERE kind = 'purchase')").alias('n_purchases'),
        pl.sql_expr('SUM(amount)').alias('spend'),
        pl.sql_expr('MAX(ts)').alias('last_seen'),
    )
    return lf
```

The arguments of the function are the input ports of the transform, so a `python` transform can run it with the same `inputs`.
A transform with several outputs becomes a function that returns a `TypedDict`, with one field for each output.
Some ops, such as `join_fuzzy`, use [functions of the `datenstrecke` package](../reference/python-api.md#functions-on-tables).

## Related pages

- See the [op reference](../reference/ops.md) for the fields of every op.
- See [Write a Python transform](python-steps.md) for transformations that need code.
- See [Check your data](checks.md) to guard the dataset that a transform writes.
